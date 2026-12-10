"""按路由顺序播放已保存的响应变体。"""

from __future__ import annotations

import copy
import json
import os
import tempfile
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from mockdock.response_variants import route_id


class OrderedResponsePlaybackStore:
    """保存路由级播放序列，并为并发请求分配下一响应。"""

    def __init__(self, routes: list[dict[str, Any]], path: Path | None = None) -> None:
        self.path = path
        self._lock = threading.RLock()
        self._route_ids = {route_id(route) for route in routes}
        self._sequences: dict[str, dict[str, Any]] = {}
        self._cursor: dict[str, tuple[int, int]] = {}
        self._progress: dict[str, dict[str, Any]] = {}
        if path is not None and path.is_file():
            self._load()

    def register_route(self, route: dict[str, Any]) -> None:
        """注册新增路由。"""
        with self._lock:
            identifier = route_id(route)
            if identifier in self._route_ids:
                raise ValueError(f"路由已存在：{identifier}")
            self._route_ids.add(identifier)

    def unregister_route(self, route: dict[str, Any]) -> None:
        """移除新增路由失败后的临时注册。"""
        with self._lock:
            identifier = route_id(route)
            self._route_ids.discard(identifier)
            self._sequences.pop(identifier, None)
            self._cursor.pop(identifier, None)
            self._progress.pop(identifier, None)

    def list_routes(self) -> list[dict[str, Any]]:
        with self._lock:
            return [self._state(identifier) for identifier in sorted(self._route_ids)]

    def get(self, identifier: str) -> dict[str, Any]:
        with self._lock:
            self._require_route(identifier)
            return self._state(identifier)

    def configure(self, identifier: str, steps: Any, mode: Any) -> dict[str, Any]:
        with self._lock:
            self._require_route(identifier)
            checked_steps = self._validate_steps(steps)
            if not isinstance(mode, str) or mode not in {"hold", "loop"}:
                raise ValueError("播放结束方式必须是保持末步或循环播放")

            old_sequence = self._sequences.get(identifier)
            old_cursor = self._cursor.get(identifier)
            old_progress = self._progress.get(identifier)
            self._sequences[identifier] = {"steps": checked_steps, "mode": mode}
            self._reset_progress(identifier)
            try:
                self._save()
            except BaseException:
                if old_sequence is None:
                    self._sequences.pop(identifier, None)
                    self._cursor.pop(identifier, None)
                    self._progress.pop(identifier, None)
                else:
                    self._sequences[identifier] = old_sequence
                    self._cursor[identifier] = old_cursor or (0, 0)
                    self._progress[identifier] = old_progress or self._initial_progress()
                raise
            return self._state(identifier)

    def clear(self, identifier: str) -> dict[str, Any]:
        with self._lock:
            self._require_route(identifier)
            old_sequence = self._sequences.pop(identifier, None)
            old_cursor = self._cursor.pop(identifier, None)
            old_progress = self._progress.pop(identifier, None)
            try:
                self._save()
            except BaseException:
                if old_sequence is not None:
                    self._sequences[identifier] = old_sequence
                    self._cursor[identifier] = old_cursor or (0, 0)
                    self._progress[identifier] = old_progress or self._initial_progress()
                raise
            return self._state(identifier)

    def reset(self, identifier: str) -> dict[str, Any]:
        with self._lock:
            self._require_route(identifier)
            self._reset_progress(identifier)
            return self._state(identifier)

    def next_variant_id(self, identifier: str) -> str | None:
        """返回本次请求对应的变体 ID，并原子推进到下一次请求。"""
        with self._lock:
            self._require_route(identifier)
            sequence = self._sequences.get(identifier)
            if sequence is None:
                return None

            steps = sequence["steps"]
            index, repeated = self._cursor[identifier]
            held = False
            if index >= len(steps):
                if sequence["mode"] == "loop":
                    index, repeated = 0, 0
                else:
                    index = len(steps) - 1
                    repeated = self._progress[identifier]["current_repeat"]
                    held = True

            step = steps[index]
            next_repeat = repeated + 1
            if held:
                next_repeat = min(next_repeat, step["repeat"])
            progress = self._progress[identifier]
            progress["current_step"] = index + 1
            progress["current_repeat"] = next_repeat
            progress["requests_in_step"] = next_repeat
            progress["total_requests"] += 1
            progress["completed"] = (
                sequence["mode"] == "hold"
                and (held or index == len(steps) - 1 and next_repeat >= step["repeat"])
            )
            progress["held"] = held

            if held:
                self._cursor[identifier] = (len(steps), 0)
            elif next_repeat >= step["repeat"]:
                self._cursor[identifier] = (index + 1, 0)
            else:
                self._cursor[identifier] = (index, next_repeat)
            return step["variant_id"]

    @staticmethod
    def _validate_steps(value: Any) -> list[dict[str, Any]]:
        if not isinstance(value, list) or not value:
            raise ValueError("播放序列至少需要一个步骤")
        checked = []
        for index, step in enumerate(value, start=1):
            if not isinstance(step, Mapping):
                raise ValueError(f"第 {index} 步必须是 JSON 对象")
            variant_id = step.get("variant_id")
            repeat = step.get("repeat", 1)
            if not isinstance(variant_id, str) or not variant_id.strip():
                raise ValueError(f"第 {index} 步必须选择响应变体")
            if isinstance(repeat, bool) or not isinstance(repeat, int) or repeat < 1:
                raise ValueError(f"第 {index} 步的重复次数必须是正整数")
            checked.append({"variant_id": variant_id, "repeat": repeat})
        return checked

    def _load(self) -> None:
        assert self.path is not None
        with self.path.open("r", encoding="utf-8") as handle:
            saved = json.load(handle)
        if not isinstance(saved, dict) or not isinstance(saved.get("routes"), dict):
            raise ValueError(f"顺序播放文件格式无效：{self.path}")
        for identifier, entry in saved["routes"].items():
            if identifier not in self._route_ids or not isinstance(entry, Mapping):
                continue
            steps = self._validate_steps(entry.get("steps"))
            mode = entry.get("mode")
            if not isinstance(mode, str) or mode not in {"hold", "loop"}:
                raise ValueError(f"顺序播放文件的结束方式无效：{identifier}")
            self._sequences[identifier] = {"steps": steps, "mode": mode}
            self._reset_progress(identifier)

    def _state(self, identifier: str) -> dict[str, Any]:
        sequence = self._sequences.get(identifier)
        progress = self._progress.get(identifier)
        if sequence is None or progress is None:
            return {
                "id": identifier,
                "configured": False,
                "steps": [],
                "mode": "hold",
                **self._initial_progress(),
            }
        return {
            "id": identifier,
            "configured": True,
            "steps": copy.deepcopy(sequence["steps"]),
            "mode": sequence["mode"],
            **copy.deepcopy(progress),
        }

    @staticmethod
    def _initial_progress() -> dict[str, Any]:
        return {
            "current_step": None,
            "current_repeat": 0,
            "requests_in_step": 0,
            "total_requests": 0,
            "completed": False,
            "held": False,
        }

    def _reset_progress(self, identifier: str) -> None:
        sequence = self._sequences.get(identifier)
        self._cursor[identifier] = (0, 0)
        progress = self._initial_progress()
        if sequence is not None:
            progress["current_step"] = 1
        self._progress[identifier] = progress

    def _require_route(self, identifier: str) -> None:
        if identifier not in self._route_ids:
            raise KeyError(f"未找到路由：{identifier}")

    def _save(self) -> None:
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "routes": {
                identifier: copy.deepcopy(self._sequences[identifier])
                for identifier in sorted(self._sequences)
            }
        }
        handle_fd, temporary_name = tempfile.mkstemp(
            prefix=self.path.name + ".", suffix=".tmp", dir=self.path.parent
        )
        try:
            with os.fdopen(handle_fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
            os.replace(temporary_name, self.path)
        except BaseException:
            try:
                os.unlink(temporary_name)
            except FileNotFoundError:
                pass
            raise
