"""供 Mockdock 本地验证使用的简易 Webhook 接收端。"""

from __future__ import annotations

import argparse
import json
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlsplit


def main() -> None:
    parser = argparse.ArgumentParser(description="启动 Mockdock Webhook 本地接收示例")
    parser.add_argument("--主机", "--host", default="127.0.0.1", dest="host")
    parser.add_argument("--端口", "--port", type=int, default=9000, dest="port")
    args = parser.parse_args()
    fail_next = threading.Event()

    class Receiver(BaseHTTPRequestHandler):
        server_version = "MockdockWebhookReceiver/1.0"

        def log_message(self, format: str, *values: Any) -> None:
            print("[webhook-receiver] " + format % values)

        def _reply(self, status: int, value: dict[str, Any]) -> None:
            body = json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if urlsplit(self.path).path == "/__mockdock/health":
                self._reply(200, {"status": "ok"})
                return
            self._reply(404, {"message": "仅提供本地 Webhook 接收示例"})

        def do_POST(self) -> None:
            path = urlsplit(self.path).path
            if path == "/__control/fail-next":
                fail_next.set()
                self._reply(200, {"armed": True, "message": "下一次 Webhook 将返回 503"})
                return
            if path != "/webhook":
                self._reply(404, {"message": "接收端仅处理 POST /webhook"})
                return

            size = int(self.headers.get("Content-Length", "0") or 0)
            raw_body = self.rfile.read(size) if size else b""
            try:
                body: Any = json.loads(raw_body) if raw_body else None
            except (UnicodeDecodeError, json.JSONDecodeError):
                body = raw_body.decode("utf-8", errors="replace")

            print(f"\n[{datetime.now(timezone.utc).isoformat()}] 收到 {self.command} {self.path}")
            print("请求头：")
            print(json.dumps(dict(self.headers.items()), ensure_ascii=False, indent=2))
            print("请求体：")
            print(json.dumps(body, ensure_ascii=False, indent=2))

            if fail_next.is_set():
                fail_next.clear()
                self._reply(503, {"received": False, "message": "示例接收端按要求模拟失败"})
                return
            event_id = body.get("event_id") if isinstance(body, dict) else None
            self._reply(
                202,
                {
                    "received": True,
                    "event_id": event_id,
                    "received_at": datetime.now(timezone.utc).isoformat(),
                },
            )

    server = ThreadingHTTPServer((args.host, args.port), Receiver)
    print(f"Webhook 本地接收端已启动：http://{args.host}:{args.port}/webhook")
    print("发送 POST /__control/fail-next 可让下一次回调返回 503，之后可在 Mockdock 页面重放。")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("正在停止接收端…")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
