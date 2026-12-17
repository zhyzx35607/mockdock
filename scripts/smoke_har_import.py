#!/usr/bin/env python3
"""Exercise HAR import, persistence, activation, and HTTP replay."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import threading
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mockdock.server import create_server


def _post_json(url: str, payload: object) -> tuple[int, dict[str, object]]:
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=5) as response:
        return response.status, json.load(response)


def main() -> int:
    expected_body = {"message": "replayed from HAR", "source": "fixture"}
    expected_content_type = "application/json; charset=utf-8"

    with tempfile.TemporaryDirectory(prefix="mockdock-har-import-") as directory:
        scratch = Path(directory)
        spec_path = scratch / "service.json"
        fixture_path = scratch / "fixture.har"
        store_path = scratch / "har-routes.json"
        spec_path.write_text(
            json.dumps(
                {
                    "openapi": "3.0.3",
                    "info": {"title": "HAR import smoke", "version": "1.0.0"},
                    "paths": {
                        "/existing": {
                            "get": {
                                "responses": {
                                    "200": {"description": "Existing route"}
                                }
                            }
                        }
                    },
                }
            ),
            encoding="utf-8",
        )
        fixture_path.write_text(
            json.dumps(
                {
                    "log": {
                        "version": "1.2",
                        "entries": [
                            {
                                "request": {
                                    "method": "GET",
                                    "url": "http://fixture.test/api/har-smoke",
                                    "headers": [],
                                },
                                "response": {
                                    "status": 202,
                                    "headers": [
                                        {"name": "Content-Type", "value": expected_content_type}
                                    ],
                                    "content": {
                                        "mimeType": "application/json",
                                        "text": json.dumps(expected_body),
                                    },
                                },
                            }
                        ],
                    }
                }
            ),
            encoding="utf-8",
        )

        server = create_server(spec_path, port=0, har_store_path=store_path)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        base_url = f"http://127.0.0.1:{server.server_port}"
        try:
            status, imported = _post_json(
                f"{base_url}/_mockdock/har/import",
                {"har": json.loads(fixture_path.read_text(encoding="utf-8")), "selected": [0]},
            )
            if status != 200 or imported.get("saved_to") != str(store_path):
                raise AssertionError(f"HAR import did not save the selected entry: {imported!r}")
            if imported.get("routes", [{}])[0].get("path") != "/api/har-smoke":
                raise AssertionError(f"HAR import returned an unexpected route: {imported!r}")

            saved = json.loads(store_path.read_text(encoding="utf-8"))
            if saved.get("routes", [{}])[0].get("response_body") != expected_body:
                raise AssertionError(f"HAR route was not persisted: {saved!r}")

            with urlopen(f"{base_url}/_mockdock/routes", timeout=5) as response:
                active_routes = json.load(response).get("routes", [])
            active_route = next(
                (
                    route
                    for route in active_routes
                    if route.get("method") == "GET"
                    and route.get("path") == "/api/har-smoke"
                    and route.get("is_har")
                ),
                None,
            )
            if active_route is None:
                raise AssertionError("Imported HAR route was not activated")

            with urlopen(f"{base_url}/api/har-smoke", timeout=5) as response:
                response_status = response.status
                response_content_type = response.headers.get("Content-Type")
                response_body = json.loads(response.read().decode("utf-8"))
            if (
                response_status != 202
                or response_content_type != expected_content_type
                or response_body != expected_body
            ):
                raise AssertionError(
                    "HAR replay mismatch: "
                    f"status={response_status}, content-type={response_content_type!r}, "
                    f"body={response_body!r}"
                )
        finally:
            server.shutdown()
            server.server_close()
            worker.join(timeout=2)

    print("HAR import smoke passed: entry saved, activated, and replayed over HTTP.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
