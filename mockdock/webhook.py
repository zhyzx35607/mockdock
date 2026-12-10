"""In-memory webhook configuration and delivery history for the playground."""

from __future__ import annotations

import copy
import http.client
import json
import re
import threading
import uuid
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from typing import Any


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _http_url(value: str | None, label: str) -> str:
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise ValueError(f"{label}必须是 HTTP 或 HTTPS URL")
    value = value.strip()
    if value:
        try:
            parsed = urlsplit(value)
            valid = parsed.scheme in {"http", "https"} and bool(parsed.hostname)
            parsed.port  # Validate explicitly supplied ports.
        except ValueError:
            valid = False
        if not valid:
            raise ValueError(f"{label}必须是有效的 HTTP 或 HTTPS URL")
    return value


class WebhookPlayground:
    """Store a callback URL and its delivery attempts for one mock server."""

    def __init__(self) -> None:
        self._url = ""
        self._events: dict[str, dict[str, Any]] = {}
        self._order: list[str] = []
        self._playground_url = ""
        self._playground_events: dict[str, dict[str, Any]] = {}
        self._playground_order: list[str] = []
        self._lock = threading.Lock()

    def configure(self, url: str | None) -> dict[str, Any]:
        url = _http_url(url, "回调地址")
        with self._lock:
            self._url = url
            return {"url": self._url, "enabled": bool(self._url)}

    def configure_playground(self, url: str | None) -> dict[str, Any]:
        url = _http_url(url, "接收地址")
        with self._lock:
            self._playground_url = url
            return {"url": self._playground_url, "enabled": bool(self._playground_url)}

    def playground_config(self) -> dict[str, Any]:
        with self._lock:
            return {"url": self._playground_url, "enabled": bool(self._playground_url)}

    def playground_events(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                copy.deepcopy(self._playground_events[event_id])
                for event_id in reversed(self._playground_order)
            ]

    def playground_event(self, event_id: str) -> dict[str, Any] | None:
        with self._lock:
            record = self._playground_events.get(event_id)
            return copy.deepcopy(record) if record is not None else None

    def send_playground_event(
        self, event_name: str, headers: dict[str, Any], payload: Any
    ) -> dict[str, Any]:
        if not isinstance(event_name, str) or not event_name.strip():
            raise ValueError("事件名称不能为空")
        event_name = event_name.strip()
        if not isinstance(headers, dict):
            raise ValueError("请求头必须是 JSON 对象")

        try:
            body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
            payload = json.loads(body.decode("utf-8"))
        except (TypeError, ValueError) as error:
            raise ValueError("事件载荷必须是有效的 JSON") from error

        request_headers: dict[str, str] = {}
        header_names: set[str] = set()
        for name, value in headers.items():
            if not isinstance(name, str) or not re.fullmatch(
                r"[!#$%&'*+.^_`|~0-9A-Za-z-]+", name
            ):
                raise ValueError("请求头名称格式无效")
            if name.lower() in header_names:
                raise ValueError("请求头名称不能重复")
            header_names.add(name.lower())
            if not isinstance(value, str) or any(
                (ord(character) < 32 and character != "\t") or ord(character) == 127
                for character in value
            ):
                raise ValueError("请求头值必须是有效的文本")
            request_headers[name] = value

        if "content-type" not in header_names:
            request_headers["Content-Type"] = "application/json; charset=utf-8"
        if "x-mockdock-event" not in header_names:
            request_headers["X-Mockdock-Event"] = event_name

        with self._lock:
            target_url = self._playground_url
        if not target_url:
            raise ValueError("请先配置 Webhook 接收地址")

        event_id = uuid.uuid4().hex
        sent_at = _now()
        record: dict[str, Any] = {
            "id": event_id,
            "event_name": event_name,
            "sent_at": sent_at,
            "target_url": target_url,
            "request": {
                "method": "POST",
                "url": target_url,
                "headers": request_headers,
                "body": payload,
            },
            "attempts": [],
            "status": "pending",
            "response_status": None,
            "response_headers": {},
            "response_body": "",
            "error": "",
        }
        with self._lock:
            self._playground_events[event_id] = record
            self._playground_order.append(event_id)
            self._trim_playground_events()

        self._send_playground(event_id, target_url, request_headers, body)
        return self.playground_event(event_id) or record

    def replay_playground_event(self, event_id: str) -> dict[str, Any] | None:
        with self._lock:
            record = self._playground_events.get(event_id)
            if record is None:
                return None
            target_url = record["target_url"]
            headers = copy.deepcopy(record["request"]["headers"])
            payload = copy.deepcopy(record["request"]["body"])
        body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self._send_playground(event_id, target_url, headers, body)
        return self.playground_event(event_id)

    def _trim_playground_events(self) -> None:
        while len(self._playground_order) > 100:
            oldest_id = self._playground_order.pop(0)
            self._playground_events.pop(oldest_id, None)

    def _send_playground(
        self,
        event_id: str,
        target_url: str,
        headers: dict[str, str],
        body: bytes,
    ) -> None:
        attempt: dict[str, Any] = {
            "attempted_at": _now(),
            "status": "failed",
            "response_status": None,
            "response_headers": {},
            "response_body": "",
            "error": "",
        }
        try:
            request = Request(target_url, data=body, headers=headers, method="POST")
            with urlopen(request, timeout=3) as response:
                attempt["response_status"] = response.status
                attempt["response_headers"] = dict(response.headers.items())
                attempt["response_body"] = response.read().decode("utf-8", errors="replace")
                attempt["status"] = "success" if 200 <= response.status < 300 else "failed"
        except HTTPError as error:
            attempt["response_status"] = error.code
            attempt["response_headers"] = dict(error.headers.items()) if error.headers else {}
            attempt["response_body"] = error.read().decode("utf-8", errors="replace")
            attempt["error"] = f"接收端返回 HTTP {error.code}"
        except (URLError, OSError, ValueError, http.client.HTTPException) as error:
            reason = error.reason if isinstance(error, URLError) else error
            attempt["error"] = str(reason) or error.__class__.__name__

        with self._lock:
            record = self._playground_events.get(event_id)
            if record is None:
                return
            record["attempts"].append(attempt)
            for key in ("status", "response_status", "response_headers", "response_body", "error"):
                record[key] = attempt[key]

    def config(self) -> dict[str, Any]:
        with self._lock:
            return {"url": self._url, "enabled": bool(self._url)}

    def events(self) -> list[dict[str, Any]]:
        with self._lock:
            return [copy.deepcopy(self._events[event_id]) for event_id in reversed(self._order)]

    def event(self, event_id: str) -> dict[str, Any] | None:
        with self._lock:
            record = self._events.get(event_id)
            return copy.deepcopy(record) if record is not None else None

    def dispatch(
        self, request_info: dict[str, Any], response_info: dict[str, Any]
    ) -> dict[str, Any] | None:
        with self._lock:
            callback_url = self._url
        if not callback_url:
            return None

        event_id = uuid.uuid4().hex
        sent_at = _now()
        callback_headers = {
            "Content-Type": "application/json; charset=utf-8",
            "X-Mockdock-Event-ID": event_id,
        }
        payload = {
            "event_id": event_id,
            "event": "mock.request",
            "sent_at": sent_at,
            "request": copy.deepcopy(request_info),
            "response": copy.deepcopy(response_info),
        }
        record: dict[str, Any] = {
            "id": event_id,
            "sent_at": sent_at,
            "callback_url": callback_url,
            "callback_method": "POST",
            "callback_headers": callback_headers,
            "request": copy.deepcopy(request_info),
            "response": copy.deepcopy(response_info),
            "callback_payload": payload,
            "attempts": [],
            "status": "pending",
            "response_status": None,
            "response_headers": {},
            "response_body": "",
            "error": "",
        }
        with self._lock:
            self._events[event_id] = record
            self._order.append(event_id)

        self._send(event_id, callback_url, payload)
        return self.event(event_id)

    def replay(self, event_id: str) -> dict[str, Any] | None:
        with self._lock:
            record = self._events.get(event_id)
            if record is None:
                return None
            callback_url = record["callback_url"]
            payload = copy.deepcopy(record["callback_payload"])
        self._send(event_id, callback_url, payload)
        return self.event(event_id)

    def _send(self, event_id: str, callback_url: str, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        attempt: dict[str, Any] = {
            "attempted_at": _now(),
            "status": "failed",
            "response_status": None,
            "response_headers": {},
            "response_body": "",
            "error": "",
        }
        try:
            request = Request(
                callback_url,
                data=body,
                headers={"Content-Type": "application/json; charset=utf-8", "X-Mockdock-Event-ID": event_id},
                method="POST",
            )
            with urlopen(request, timeout=3) as response:
                attempt["response_status"] = response.status
                attempt["response_headers"] = dict(response.headers.items())
                attempt["response_body"] = response.read().decode("utf-8", errors="replace")
                attempt["status"] = "success" if 200 <= response.status < 300 else "failed"
        except HTTPError as error:
            attempt["response_status"] = error.code
            attempt["response_headers"] = dict(error.headers.items()) if error.headers else {}
            attempt["response_body"] = error.read().decode("utf-8", errors="replace")
            attempt["error"] = f"接收端返回 HTTP {error.code}"
        except (URLError, OSError, ValueError, http.client.HTTPException) as error:
            reason = error.reason if isinstance(error, URLError) else error
            attempt["error"] = str(reason) or error.__class__.__name__

        with self._lock:
            record = self._events.get(event_id)
            if record is None:
                return
            record["attempts"].append(attempt)
            for key in ("status", "response_status", "response_headers", "response_body", "error"):
                record[key] = attempt[key]


playground = WebhookPlayground()

