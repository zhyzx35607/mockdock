"""临时 Webhook 地址及收到的请求。"""

from __future__ import annotations

import copy
import json
import os
import re
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from mockdock.redaction import redact_raw_body, redact_request_body, redact_sensitive_fields


EVENT_LIMIT = 200


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _query_mapping(query: Any) -> dict[str, list[str]]:
    if not isinstance(query, dict):
        return {}
    return {
        str(key): [str(value) for value in (values if isinstance(values, list) else [values])]
        for key, values in query.items()
    }


class WebhookCaptureStore:
    """保存临时接收地址和有限数量的捕获请求；传入文件路径时会写入本地 JSON。"""

    def __init__(self, store_path: str | Path | None = None) -> None:
        self._path = Path(store_path).expanduser() if store_path is not None else None
        self._endpoints: dict[str, dict[str, Any]] = {}
        self._events: dict[str, list[dict[str, Any]]] = {}
        self._lock = threading.RLock()
        if self._path is not None and self._path.exists():
            with self._path.open("r", encoding="utf-8") as handle:
                saved = json.load(handle)
            if not isinstance(saved, dict) or not isinstance(saved.get("endpoints", []), list):
                raise ValueError(f"Webhook 捕获文件格式错误：{self._path}")
            migrated = False
            for endpoint in saved.get("endpoints", []):
                if not isinstance(endpoint, dict) or not isinstance(endpoint.get("id"), str):
                    continue
                endpoint_id = endpoint["id"]
                self._endpoints[endpoint_id] = endpoint
                events = saved.get("requests", {}).get(endpoint_id, [])
                loaded_events = events[-EVENT_LIMIT:] if isinstance(events, list) else []
                safe_events = []
                for event in loaded_events:
                    if not isinstance(event, dict):
                        migrated = True
                        continue
                    safe_event = self._sanitize_event(endpoint, event)
                    if safe_event != event:
                        migrated = True
                    safe_events.append(safe_event)
                self._events[endpoint_id] = safe_events
            if migrated:
                self._persist()

    def _persist(self) -> None:
        if self._path is None:
            return
        payload = json.dumps(
            {"endpoints": list(self._endpoints.values()), "requests": self._events},
            ensure_ascii=False,
            indent=2,
        )
        self._path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(
            prefix=self._path.name + ".", suffix=".tmp", dir=self._path.parent
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.write("\n")
            os.replace(temporary, self._path)
        except BaseException:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass
            raise

    def create_endpoint(
        self, base_url: str | None = None, name: str | None = None
    ) -> dict[str, Any]:
        token = uuid.uuid4().hex
        path = f"/__mockdock/webhook/{token}"
        endpoint: dict[str, Any] = {
            "id": uuid.uuid4().hex,
            "token": token,
            "name": name.strip()[:80] if isinstance(name, str) and name.strip() else "临时 Webhook",
            "path": path,
            "url": f"{base_url.rstrip('/')}{path}" if isinstance(base_url, str) and base_url else path,
            "created_at": _now(),
        }
        with self._lock:
            self._endpoints[endpoint["id"]] = endpoint
            self._events[endpoint["id"]] = []
            self._persist()
            return copy.deepcopy(endpoint)

    def list_endpoints(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                {**copy.deepcopy(endpoint), "requests_count": len(self._events.get(endpoint_id, []))}
                for endpoint_id, endpoint in reversed(list(self._endpoints.items()))
            ]

    def get_endpoint(self, endpoint_id: str) -> dict[str, Any] | None:
        with self._lock:
            endpoint = self._endpoints.get(endpoint_id)
            if endpoint is None:
                return None
            return {**copy.deepcopy(endpoint), "requests_count": len(self._events.get(endpoint_id, []))}

    def get_by_token(self, token: str) -> dict[str, Any] | None:
        with self._lock:
            endpoint = next(
                (item for item in self._endpoints.values() if item.get("token") == token), None
            )
            return copy.deepcopy(endpoint) if endpoint else None

    def delete_endpoint(self, endpoint_id: str) -> bool:
        with self._lock:
            if endpoint_id not in self._endpoints:
                return False
            del self._endpoints[endpoint_id]
            self._events.pop(endpoint_id, None)
            self._persist()
            return True

    def capture_request(
        self,
        endpoint_id: str,
        method: str,
        path: str,
        headers: dict[str, Any],
        query: dict[str, Any] | None = None,
        body: Any = None,
        raw_body: str = "",
        content_type: str = "",
    ) -> dict[str, Any] | None:
        with self._lock:
            if endpoint_id not in self._endpoints:
                return None
            endpoint = self._endpoints[endpoint_id]
            event: dict[str, Any] = {
                "id": uuid.uuid4().hex,
                "timestamp": _now(),
                "method": method.upper(),
                "path": path,
                "url": endpoint["url"],
                "headers": headers,
                "query": query or {},
                "body": body,
                "raw_body": raw_body,
                "content_type": content_type,
            }
            event = self._sanitize_event(endpoint, event)
            events = self._events.setdefault(endpoint_id, [])
            events.append(event)
            del events[:-EVENT_LIMIT]
            self._persist()
            return copy.deepcopy(event)

    @staticmethod
    def _sanitize_event(endpoint: dict[str, Any], event: dict[str, Any]) -> dict[str, Any]:
        safe_event = copy.deepcopy(event)
        endpoint_path = endpoint.get("path", "")
        if isinstance(endpoint_path, str) and endpoint_path:
            for field in ("path", "url"):
                value = safe_event.get(field)
                if isinstance(value, str):
                    safe_event[field] = value.replace(endpoint_path, "/__mockdock/webhook", 1)
        if isinstance(safe_event.get("headers"), dict):
            safe_event["headers"] = redact_sensitive_fields(safe_event["headers"])
        if isinstance(safe_event.get("query"), dict):
            safe_event["query"] = _query_mapping(
                redact_sensitive_fields(safe_event["query"])
            )
        if "body" in safe_event:
            safe_event["body"] = redact_request_body(safe_event["body"])
        raw_body = safe_event.get("raw_body")
        if isinstance(raw_body, str):
            safe_event["raw_body"] = redact_raw_body(raw_body)
        return safe_event

    def list_requests(self, endpoint_id: str) -> list[dict[str, Any]] | None:
        with self._lock:
            if endpoint_id not in self._endpoints:
                return None
            return copy.deepcopy(list(reversed(self._events.get(endpoint_id, []))))

    def get_request(self, endpoint_id: str, event_id: str) -> dict[str, Any] | None:
        with self._lock:
            if endpoint_id not in self._endpoints:
                return None
            return next(
                (copy.deepcopy(event) for event in self._events.get(endpoint_id, []) if event["id"] == event_id),
                None,
            )

    def clear_requests(self, endpoint_id: str) -> bool:
        with self._lock:
            if endpoint_id not in self._endpoints:
                return False
            self._events[endpoint_id] = []
            self._persist()
            return True

    def create_route_draft(self, endpoint_id: str, event_id: str) -> dict[str, Any] | None:
        event = self.get_request(endpoint_id, event_id)
        if event is None:
            return None
        path = event["path"]
        # The receiver's reserved prefix cannot be a normal route; keep the
        # tokenized suffix as an editable starting point for the future route.
        route_path = re.sub(r"^/__mockdock/webhook(?:/[0-9a-f]+)?", "/webhook", path)
        if not route_path.startswith("/") or route_path.startswith("//"):
            route_path = "/webhook"
        query = _query_mapping(event.get("query"))
        request_body = event.get("body")
        if request_body is None and event.get("raw_body"):
            request_body = event["raw_body"]
        return {
            "method": event["method"],
            "path": route_path,
            "query": query,
            "headers": copy.deepcopy(event.get("headers", {})),
            "request_body": copy.deepcopy(request_body),
            "response_status": 200,
            "response_body": {},
        }


__all__ = ["WebhookCaptureStore"]
