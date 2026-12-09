"""In-memory webhook configuration and delivery history for the playground."""

from __future__ import annotations

import copy
import http.client
import json
import threading
import uuid
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from typing import Any


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class WebhookPlayground:
    """Store a callback URL and its delivery attempts for one mock server."""

    def __init__(self) -> None:
        self._url = ""
        self._events: dict[str, dict[str, Any]] = {}
        self._order: list[str] = []
        self._lock = threading.Lock()

    def configure(self, url: str | None) -> dict[str, Any]:
        if url is None:
            url = ""
        if not isinstance(url, str):
            raise ValueError("回调地址必须是 HTTP 或 HTTPS URL")
        url = url.strip()
        if url:
            try:
                parsed = urlsplit(url)
                valid = parsed.scheme in {"http", "https"} and bool(parsed.hostname)
                parsed.port  # Validate that an explicitly supplied port is numeric and in range.
            except ValueError:
                valid = False
            if not valid:
                raise ValueError("回调地址必须是有效的 HTTP 或 HTTPS URL")
        with self._lock:
            self._url = url
            return {"url": self._url, "enabled": bool(self._url)}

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

