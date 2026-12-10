#!/bin/sh
set -eu

base_url=${MOCKDOCK_URL:-http://127.0.0.1:8000}
base_url=${base_url%/}
exec python3 - "$base_url" <<'PY'
import json
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen


base_url = sys.argv[1]
route_id = "GET /api/orders/{orderId}"
expected_steps = [
    {"variant_id": "processing", "repeat": 2},
    {"variant_id": "succeeded", "repeat": 1},
]


def request_json(path, method="GET", payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(
        base_url + path,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data is not None else {},
    )
    try:
        response = urlopen(request, timeout=5)
    except HTTPError as error:
        response = error
    with response:
        body = response.read()
        return response.status, json.loads(body) if body else None


def route_progress():
    status, result = request_json("/_mockdock/ordered-response-playback")
    if status != 200:
        raise SystemExit(f"读取播放进度失败：HTTP {status}")
    route = next(
        (item for item in result.get("routes", []) if item.get("id") == route_id),
        None,
    )
    if route is None or not route.get("configured"):
        raise SystemExit("未找到已配置的订单顺序播放序列，请先在网页中保存序列。")
    if route.get("steps") != expected_steps:
        raise SystemExit("订单序列应为处理中 2 次、处理成功 1 次，请检查网页配置。")
    if route.get("mode") not in {"hold", "loop"}:
        raise SystemExit(f"不支持的播放结束方式：{route.get('mode')}")
    return route


def check_progress(phase):
    route = route_progress()
    expected = {
        "reset": {
            "current_step": 1,
            "current_repeat": 0,
            "total_requests": 0,
            "held": False,
        },
        "sequence": {
            "current_step": 2,
            "current_repeat": 1,
            "total_requests": 3,
            "held": False,
        },
        "reset-request": {
            "current_step": 1,
            "current_repeat": 1,
            "total_requests": 1,
            "held": False,
        },
    }
    if phase == "follow-up":
        if route["mode"] == "hold":
            expected[phase] = {"current_step": 2, "total_requests": 4, "held": True}
        else:
            expected[phase] = {
                "current_step": 1,
                "current_repeat": 1,
                "total_requests": 4,
                "held": False,
            }
    for key, value in expected[phase].items():
        if route.get(key) != value:
            raise SystemExit(
                f"播放进度不符（{phase}）：{key} 预期 {value}，实际 {route.get(key)}。"
            )
    print(
        f"网页播放进度：{route['mode']}，第 {route.get('current_step')} 步，"
        f"累计 {route.get('total_requests')} 次请求"
    )


def check_response(number, expected_http, expected_state):
    status, body = request_json("/api/orders/order-1001")
    if status != expected_http or body.get("status") != expected_state:
        raise SystemExit(
            f"第 {number} 次请求预期 HTTP {expected_http}、状态 {expected_state}，"
            f"实际 HTTP {status}、状态 {body.get('status')}。"
        )
    print(f"第 {number} 次请求：HTTP {status}，订单状态 {expected_state}")


status, result = request_json(
    "/_mockdock/ordered-response-playback/reset",
    "POST",
    {"route_id": route_id},
)
if status != 200:
    raise SystemExit(f"重置播放进度失败：HTTP {status}")
check_progress("reset")

check_response(1, 202, "processing")
check_response(2, 202, "processing")
check_response(3, 200, "succeeded")
check_progress("sequence")

route = route_progress()
if route["mode"] == "hold":
    check_response(4, 200, "succeeded")
else:
    check_response(4, 202, "processing")
check_progress("follow-up")

status, result = request_json(
    "/_mockdock/ordered-response-playback/reset",
    "POST",
    {"route_id": route_id},
)
if status != 200:
    raise SystemExit(f"重置播放进度失败：HTTP {status}")
check_progress("reset")
check_response(1, 202, "processing")
check_progress("reset-request")
PY
