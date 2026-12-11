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
    {"variant_id": "queued", "repeat": 1},
    {"variant_id": "processing", "repeat": 1},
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
        raise SystemExit("订单序列应为排队、处理中、处理完成各 1 次，请检查网页配置。")
    return route


def configure_mode(mode):
    status, result = request_json(
        "/_mockdock/ordered-response-playback",
        "PUT",
        {"route_id": route_id, "steps": expected_steps, "mode": mode},
    )
    if status != 200:
        mode_name = "保持最后一步" if mode == "hold" else "循环播放"
        raise SystemExit(f"切换为{mode_name}失败：HTTP {status}，{result}")
    return result


def check_progress(phase):
    route = route_progress()
    phase_name = {
        "reset": "重置后",
        "hold-sequence": "保持末步",
        "reset-request": "重置后首次请求",
        "loop-sequence": "循环播放",
    }[phase]
    expected = {
        "reset": {
            "current_step": 1,
            "current_repeat": 0,
            "total_requests": 0,
            "held": False,
        },
        "hold-sequence": {
            "current_step": 3,
            "current_repeat": 1,
            "requests_in_step": 1,
            "total_requests": 4,
            "completed": True,
            "held": True,
        },
        "reset-request": {
            "current_step": 1,
            "current_repeat": 1,
            "total_requests": 1,
            "held": False,
        },
        "loop-sequence": {
            "current_step": 1,
            "current_repeat": 1,
            "requests_in_step": 1,
            "total_requests": 4,
            "completed": False,
            "held": False,
        },
    }
    for key, value in expected[phase].items():
        if route.get(key) != value:
            raise SystemExit(
                f"播放进度不符（{phase_name}）：{key} 预期 {value}，实际 {route.get(key)}。"
            )
    print(f"播放进度：{phase_name}，第 {route.get('current_step')} 步，累计 {route.get('total_requests')} 次请求")


def check_response(number, expected_http, expected_state):
    status, body = request_json("/api/orders/order-1001")
    if status != expected_http or body.get("status") != expected_state:
        raise SystemExit(
            f"第 {number} 次请求预期 HTTP {expected_http}、状态 {expected_state}，"
            f"实际 HTTP {status}、状态 {body.get('status')}。"
        )
    state_name = {"queued": "排队", "processing": "处理中", "succeeded": "完成"}[expected_state]
    print(f"第 {number} 次请求：HTTP {status}，订单状态{state_name}（{expected_state}）")


route_progress()
configure_mode("hold")
status, result = request_json("/_mockdock/ordered-response-playback/reset", "POST", {"route_id": route_id})
if status != 200:
    raise SystemExit(f"重置播放进度失败：HTTP {status}")
check_progress("reset")

check_response(1, 202, "queued")
check_response(2, 202, "processing")
check_response(3, 200, "succeeded")
check_response(4, 200, "succeeded")
check_progress("hold-sequence")

status, result = request_json(
    "/_mockdock/ordered-response-playback/reset",
    "POST",
    {"route_id": route_id},
)
if status != 200:
    raise SystemExit(f"重置播放进度失败：HTTP {status}")
check_progress("reset")
check_response(1, 202, "queued")
check_progress("reset-request")

configure_mode("loop")
check_progress("reset")
check_response(1, 202, "queued")
check_response(2, 202, "processing")
check_response(3, 200, "succeeded")
check_response(4, 202, "queued")
check_progress("loop-sequence")

status, result = request_json("/_mockdock/ordered-response-playback/reset", "POST", {"route_id": route_id})
if status != 200:
    raise SystemExit(f"循环后重置播放进度失败：HTTP {status}")
configure_mode("hold")
check_progress("reset")
print("验证完成：保持末步、重置、循环播放均正常；序列已恢复为保持最后一步。")
PY
