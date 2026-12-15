"""Local WorkBuddy mock models, scenarios, and sanitized replay storage."""

from __future__ import annotations

import copy
import json
import os
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from mockdock.redaction import REDACTED_VALUE, is_sensitive_name, redact_request_body


MODEL_CATALOG = (
    {
        "id": "workbuddy-local",
        "object": "model",
        "owned_by": "mockdock-local",
        "description": "WorkBuddy 本地模拟模型",
        "capabilities": {"chat_completions": True},
    },
    {
        "id": "workbuddy-local-fast",
        "object": "model",
        "owned_by": "mockdock-local",
        "description": "WorkBuddy 快速本地模拟模型",
        "capabilities": {"chat_completions": True},
    },
)
SCENARIOS = ("success", "rate_limit", "timeout")
REPLAY_LIMIT = 200
_MODEL_IDS = frozenset(model["id"] for model in MODEL_CATALOG)
_SCENARIO_ALIASES = {"rate-limit": "rate_limit"}
_BODY_FIELDS = frozenset({"body", "request_body", "requestbody", "response_body", "responsebody"})
_URL_FIELDS = frozenset(
    {
        "url",
        "uri",
        "path",
        "request_url",
        "requesturl",
        "request_uri",
        "requesturi",
        "request_path",
        "requestpath",
    }
)
_HEADER_FIELDS = frozenset({"header", "headers", "request_headers", "requestheaders"})
_QUERY_FIELDS = frozenset({"query", "query_string", "querystring", "params", "parameters"})


def _field_name(value: Any) -> str:
    return str(value).replace("-", "_").lower()


def _sanitize_query_string(value: str) -> str:
    leading_question = value.startswith("?")
    raw_query = value[1:] if leading_question else value
    pairs = parse_qsl(raw_query, keep_blank_values=True)
    if not pairs:
        return value
    safe_pairs = [
        (key, REDACTED_VALUE if is_sensitive_name(key) else item)
        for key, item in pairs
    ]
    result = urlencode(safe_pairs, doseq=True)
    return f"?{result}" if leading_question else result


def _sanitize_url(value: str) -> str:
    try:
        parsed = urlsplit(value)
        netloc = parsed.netloc.rsplit("@", 1)[-1] if "@" in parsed.netloc else parsed.netloc
        query = _sanitize_query_string(parsed.query)
        return urlunsplit((parsed.scheme, netloc, parsed.path, query, ""))
    except ValueError:
        return "[已隐藏无效 URL]"


def _sanitize_headers(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: REDACTED_VALUE if is_sensitive_name(key) else _sanitize_value(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        safe_headers = []
        for item in value:
            if isinstance(item, dict):
                name = item.get("name", item.get("key", item.get("header")))
                safe_item = copy.deepcopy(item)
                if isinstance(name, str) and is_sensitive_name(name):
                    if "value" in safe_item:
                        safe_item["value"] = REDACTED_VALUE
                    if "values" in safe_item:
                        safe_item["values"] = REDACTED_VALUE
                else:
                    safe_item = _sanitize_value(safe_item)
                safe_headers.append(safe_item)
            elif isinstance(item, (list, tuple)) and len(item) == 2:
                name, header_value = item
                safe_headers.append(
                    [name, REDACTED_VALUE if is_sensitive_name(name) else _sanitize_value(header_value)]
                )
            elif isinstance(item, str) and ":" in item:
                name, header_value = item.split(":", 1)
                safe_headers.append(
                    f"{name}:{REDACTED_VALUE}"
                    if is_sensitive_name(name.strip())
                    else f"{name}:{header_value}"
                )
            else:
                safe_headers.append(_sanitize_value(item))
        return safe_headers
    if isinstance(value, str):
        lines = value.splitlines()
        if not lines:
            return value
        safe_lines = []
        for line in lines:
            if ":" not in line:
                return "[已隐藏原始请求头]"
            name, header_value = line.split(":", 1)
            safe_lines.append(
                f"{name}:{REDACTED_VALUE}"
                if is_sensitive_name(name.strip())
                else f"{name}:{header_value}"
            )
        return "\n".join(safe_lines)
    return _sanitize_value(value)


def _sanitize_query(value: Any) -> Any:
    if isinstance(value, str):
        return _sanitize_query_string(value)
    if isinstance(value, dict):
        return {
            key: REDACTED_VALUE if is_sensitive_name(key) else _sanitize_value(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        safe_items = []
        for item in value:
            if isinstance(item, (list, tuple)) and len(item) == 2:
                key, query_value = item
                safe_items.append(
                    [key, REDACTED_VALUE if is_sensitive_name(key) else _sanitize_value(query_value)]
                )
            elif isinstance(item, dict):
                key = item.get("name", item.get("key", item.get("parameter")))
                safe_item = copy.deepcopy(item)
                if isinstance(key, str) and is_sensitive_name(key):
                    for field in ("value", "values"):
                        if field in safe_item:
                            safe_item[field] = REDACTED_VALUE
                else:
                    safe_item = _sanitize_value(safe_item)
                safe_items.append(safe_item)
            else:
                safe_items.append(_sanitize_value(item))
        return safe_items
    return _sanitize_value(value)


def _sanitize_body(value: Any) -> Any:
    if isinstance(value, str):
        try:
            decoded = json.loads(value)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return "[非 JSON 请求体已隐藏]" if value else ""
        return redact_request_body(_sanitize_value(decoded))
    return redact_request_body(_sanitize_value(value))


def _sanitize_value(value: Any) -> Any:
    if isinstance(value, dict):
        safe: dict[str, Any] = {}
        for key, item in value.items():
            name = _field_name(key)
            if is_sensitive_name(key):
                safe[key] = REDACTED_VALUE
            elif name in _HEADER_FIELDS:
                safe[key] = _sanitize_headers(item)
            elif name in _QUERY_FIELDS:
                safe[key] = _sanitize_query(item)
            elif name in _URL_FIELDS and isinstance(item, str):
                safe[key] = _sanitize_url(item)
            elif name in _BODY_FIELDS:
                safe[key] = _sanitize_body(item)
            else:
                safe[key] = _sanitize_value(item)
        return safe
    if isinstance(value, list):
        return [_sanitize_value(item) for item in value]
    if isinstance(value, tuple):
        return [_sanitize_value(item) for item in value]
    return value


def sanitize_replay(entry: dict[str, Any]) -> dict[str, Any]:
    """Return a JSON-safe replay with credentials and sensitive values removed."""
    if not isinstance(entry, dict):
        raise ValueError("回放记录必须是对象")
    try:
        safe = _sanitize_value(entry)
        return json.loads(json.dumps(safe, ensure_ascii=False, allow_nan=False))
    except (TypeError, ValueError) as error:
        raise ValueError("回放记录必须是有效 JSON 对象") from error


def build_chat_completion_response(
    model: str,
    messages: list[dict[str, Any]] | None = None,
    content: str = "Hello from local WorkBuddy.",
) -> dict[str, Any]:
    """Build a deterministic OpenAI Chat Completions-compatible mock response."""
    if not isinstance(model, str) or not model:
        raise ValueError("模型名称必须是非空文本")
    if not isinstance(content, str):
        raise ValueError("响应内容必须是文本")
    prompt_size = len(json.dumps(messages, ensure_ascii=False)) if messages is not None else 0
    completion_tokens = max(1, (len(content) + 3) // 4)
    prompt_tokens = (prompt_size + 3) // 4
    return {
        "id": f"chatcmpl-{uuid.uuid4().hex}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": "stop",
            }
        ],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        },
    }


class WorkBuddyStore:
    """Persist local model/scenario selection and sanitized chat replays."""

    def __init__(self, path: str | Path | None) -> None:
        self.path = Path(path).expanduser() if path is not None else None
        self._lock = threading.RLock()
        self._selected_model = MODEL_CATALOG[0]["id"]
        self._scenario = SCENARIOS[0]
        self._replays: list[dict[str, Any]] = []
        if self.path is not None and self.path.is_file():
            self._load()

    def get_state(self) -> dict[str, Any]:
        with self._lock:
            return {
                "models": copy.deepcopy(list(MODEL_CATALOG)),
                "selected_model": self._selected_model,
                "scenario": self._scenario,
                "scenarios": list(SCENARIOS),
            }

    def update(
        self, model: str | None = None, scenario: str | None = None
    ) -> dict[str, Any]:
        with self._lock:
            if isinstance(scenario, str):
                scenario = _SCENARIO_ALIASES.get(scenario, scenario)
            if model is not None and (not isinstance(model, str) or model not in _MODEL_IDS):
                raise ValueError(f"未知的本地 WorkBuddy 模型：{model}")
            if scenario is not None and (not isinstance(scenario, str) or scenario not in SCENARIOS):
                raise ValueError(f"未知的 WorkBuddy 场景：{scenario}")
            previous_model, previous_scenario = self._selected_model, self._scenario
            if model is not None:
                self._selected_model = model
            if scenario is not None:
                self._scenario = scenario
            try:
                self._persist()
            except BaseException:
                self._selected_model, self._scenario = previous_model, previous_scenario
                raise
            return self.get_state()

    def record(self, entry: dict[str, Any]) -> dict[str, Any]:
        safe_entry = sanitize_replay(entry)
        with self._lock:
            previous_replays = self._replays
            self._replays = [*previous_replays, safe_entry][-REPLAY_LIMIT:]
            try:
                self._persist()
            except BaseException:
                self._replays = previous_replays
                raise
            return copy.deepcopy(safe_entry)

    def list_replays(self) -> list[dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self._replays)

    def export_replays(self) -> str:
        return json.dumps(self.list_replays(), ensure_ascii=False, indent=2, allow_nan=False)

    def _load(self) -> None:
        assert self.path is not None
        with self.path.open("r", encoding="utf-8") as handle:
            saved = json.load(handle)
        if not isinstance(saved, dict):
            raise ValueError(f"WorkBuddy 保存文件格式错误：{self.path}")
        state = saved.get("state", {})
        if not isinstance(state, dict):
            raise ValueError(f"WorkBuddy 保存文件格式错误：{self.path}")
        selected_model = state.get("selected_model", self._selected_model)
        scenario = state.get("scenario", self._scenario)
        if (
            not isinstance(selected_model, str)
            or selected_model not in _MODEL_IDS
            or not isinstance(scenario, str)
            or scenario not in SCENARIOS
        ):
            raise ValueError(f"WorkBuddy 保存文件包含无效设置：{self.path}")
        replays = saved.get("replays", [])
        if not isinstance(replays, list):
            raise ValueError(f"WorkBuddy 回放保存文件格式错误：{self.path}")
        self._selected_model = selected_model
        self._scenario = scenario
        loaded: list[dict[str, Any]] = []
        migrated = False
        for replay in replays[-REPLAY_LIMIT:]:
            if not isinstance(replay, dict):
                migrated = True
                continue
            safe_replay = sanitize_replay(replay)
            migrated |= safe_replay != replay
            loaded.append(safe_replay)
        self._replays = loaded
        if migrated:
            self._persist()

    def _persist(self) -> None:
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_path = tempfile.mkstemp(
            prefix=self.path.name + ".", suffix=".tmp", dir=self.path.parent
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                json.dump(
                    {
                        "state": {
                            "selected_model": self._selected_model,
                            "scenario": self._scenario,
                        },
                        "replays": self._replays,
                    },
                    handle,
                    ensure_ascii=False,
                    indent=2,
                    allow_nan=False,
                )
                handle.write("\n")
            os.replace(temporary_path, self.path)
        except BaseException:
            try:
                os.unlink(temporary_path)
            except FileNotFoundError:
                pass
            raise
