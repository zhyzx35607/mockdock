"""临时 JSON 数据集合及其 CRUD 操作。"""

from __future__ import annotations

import copy
import json
import os
import tempfile
import threading
import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit


def _copy(value: Any) -> Any:
    return copy.deepcopy(value)


def _write_json(path: Path | None, value: Any) -> None:
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_path = tempfile.mkstemp(
        prefix=path.name + ".", suffix=".tmp", dir=path.parent
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.write("\n")
        os.replace(temporary_path, path)
    except BaseException:
        try:
            os.unlink(temporary_path)
        except FileNotFoundError:
            pass
        raise


def _collection_path(value: Any) -> str:
    if not isinstance(value, str) or not value.startswith("/"):
        raise ValueError("集合路径必须以 / 开头")
    if (
        len(value) > 2048
        or value.startswith("//")
        or "\\" in value
        or any(ord(character) < 0x20 or ord(character) == 0x7F for character in value)
    ):
        raise ValueError("集合路径无效")
    parsed = urlsplit(value)
    if parsed.path != value or parsed.query or parsed.fragment or "{" in value or "}" in value:
        raise ValueError("集合路径不能包含查询参数、片段或路径变量")
    if value == "/":
        raise ValueError("集合路径不能是根路径")
    if value == "/_mockdock" or value.startswith("/_mockdock/"):
        raise ValueError("不能使用 Mockdock 管理路径作为集合路径")
    if value == "/__mockdock" or value.startswith("/__mockdock/"):
        raise ValueError("不能使用 Mockdock 管理路径作为集合路径")
    if value != "/":
        value = value.rstrip("/")
    return value


def _id_key(value: Any) -> str:
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ValueError("记录 ID 必须是字符串或整数")
    if isinstance(value, str) and not value:
        raise ValueError("记录 ID 不能为空")
    return str(value)


class StatefulCollectionStore:
    """持久化集合定义和初始化记录，当前记录仅保存在运行进程中。"""

    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path).expanduser() if path is not None else None
        self._lock = threading.RLock()
        self._collections: dict[str, dict[str, Any]] = {}
        if self.path is not None and self.path.is_file():
            with self.path.open("r", encoding="utf-8") as handle:
                saved = json.load(handle)
            entries = saved.get("collections", []) if isinstance(saved, dict) else None
            if not isinstance(entries, list):
                raise ValueError(f"集合保存文件格式错误：{self.path}")
            for entry in entries:
                if not isinstance(entry, dict):
                    raise ValueError(f"集合保存文件格式错误：{self.path}")
                identifier = entry.get("id")
                if not isinstance(identifier, str) or not identifier:
                    raise ValueError(f"集合保存文件中的 id 无效：{self.path}")
                name = self._validate_name(entry.get("name"))
                base_path = _collection_path(entry.get("base_path"))
                id_field = self._validate_id_field(entry.get("id_field", "id"))
                initial_records = self._normalize_records(
                    entry.get("initial_records", []), id_field
                )
                if identifier in self._collections:
                    raise ValueError(f"集合保存文件包含重复 id：{identifier}")
                if any(item["base_path"] == base_path for item in self._collections.values()):
                    raise ValueError(f"集合保存文件包含重复路径：{base_path}")
                self._collections[identifier] = {
                    "id": identifier,
                    "name": name,
                    "base_path": base_path,
                    "id_field": id_field,
                    "initial_records": initial_records,
                    "records": _copy(initial_records),
                }

    @staticmethod
    def _validate_name(value: Any) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("集合名称必须是非空文本")
        return value.strip()

    @staticmethod
    def _validate_id_field(value: Any) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("ID 字段必须是非空文本")
        return value.strip()

    @classmethod
    def _normalize_records(cls, value: Any, id_field: str) -> list[dict[str, Any]]:
        if not isinstance(value, list):
            raise ValueError("记录必须是 JSON 数组")
        records: list[dict[str, Any]] = []
        used_ids: set[str] = set()
        for item in value:
            if not isinstance(item, dict):
                raise ValueError("集合中的每条记录都必须是 JSON 对象")
            record = _copy(item)
            if id_field in record and record[id_field] is not None:
                key = _id_key(record[id_field])
                if key in used_ids:
                    raise ValueError(f"记录 ID 不能重复：{key}")
                used_ids.add(key)
            records.append(record)
        next_id = cls._next_numeric_id(used_ids)
        for record in records:
            if id_field not in record or record[id_field] is None:
                while str(next_id) in used_ids:
                    next_id += 1
                record[id_field] = next_id
                used_ids.add(str(next_id))
                next_id += 1
        try:
            json.dumps(records, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError) as error:
            raise ValueError("集合记录必须是有效 JSON") from error
        return records

    @staticmethod
    def _next_numeric_id(used_ids: set[str]) -> int:
        numeric_ids = [int(value) for value in used_ids if value.isdigit()]
        return max(numeric_ids, default=0) + 1

    def _serialized(self) -> dict[str, Any]:
        return {
            "collections": [
                {
                    "id": item["id"],
                    "name": item["name"],
                    "base_path": item["base_path"],
                    "id_field": item["id_field"],
                    "initial_records": item["initial_records"],
                }
                for item in self._collections.values()
            ]
        }

    def _save(self) -> None:
        _write_json(self.path, self._serialized())

    @staticmethod
    def _snapshot(item: dict[str, Any]) -> dict[str, Any]:
        return _copy(item)

    def list_collections(self) -> list[dict[str, Any]]:
        with self._lock:
            return [self._snapshot(item) for item in self._collections.values()]

    def get(self, collection_id: str) -> dict[str, Any]:
        with self._lock:
            try:
                return self._snapshot(self._collections[collection_id])
            except KeyError:
                raise KeyError(collection_id) from None

    def create(
        self,
        name: str,
        base_path: str,
        id_field: str = "id",
        records: Any = None,
    ) -> dict[str, Any]:
        normalized_name = self._validate_name(name)
        normalized_path = _collection_path(base_path)
        normalized_id_field = self._validate_id_field(id_field)
        initial_records = self._normalize_records(
            [] if records is None else records, normalized_id_field
        )
        with self._lock:
            if any(item["base_path"] == normalized_path for item in self._collections.values()):
                raise ValueError(f"集合路径已被使用：{normalized_path}")
            identifier = str(uuid.uuid4())
            self._collections[identifier] = {
                "id": identifier,
                "name": normalized_name,
                "base_path": normalized_path,
                "id_field": normalized_id_field,
                "initial_records": initial_records,
                "records": _copy(initial_records),
            }
            try:
                self._save()
            except OSError:
                self._collections.pop(identifier, None)
                raise
            return self._snapshot(self._collections[identifier])

    def update(
        self,
        collection_id: str,
        name: str | None = None,
        base_path: str | None = None,
        id_field: str | None = None,
        records: Any = None,
    ) -> dict[str, Any]:
        with self._lock:
            if collection_id not in self._collections:
                raise KeyError(collection_id)
            previous = self._collections[collection_id]
            updated = self._snapshot(previous)
            if name is not None:
                updated["name"] = self._validate_name(name)
            if base_path is not None:
                updated["base_path"] = _collection_path(base_path)
            if id_field is not None:
                updated["id_field"] = self._validate_id_field(id_field)
            if records is not None:
                updated["initial_records"] = self._normalize_records(
                    records, updated["id_field"]
                )
                updated["records"] = _copy(updated["initial_records"])
            else:
                updated["initial_records"] = self._normalize_records(
                    updated["initial_records"], updated["id_field"]
                )
                updated["records"] = self._normalize_records(
                    updated["records"], updated["id_field"]
                )
            if any(
                identifier != collection_id and item["base_path"] == updated["base_path"]
                for identifier, item in self._collections.items()
            ):
                raise ValueError(f"集合路径已被使用：{updated['base_path']}")
            self._collections[collection_id] = updated
            try:
                self._save()
            except OSError:
                self._collections[collection_id] = previous
                raise
            return self._snapshot(updated)

    def delete(self, collection_id: str) -> None:
        with self._lock:
            if collection_id not in self._collections:
                raise KeyError(collection_id)
            previous = self._collections.pop(collection_id)
            try:
                self._save()
            except OSError:
                self._collections[collection_id] = previous
                raise

    def list_records(
        self,
        collection_id: str,
        filters: Mapping[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        with self._lock:
            item = self._get_collection(collection_id)
            selected = _copy(item["records"])
            for name, expected in (filters or {}).items():
                values = expected if isinstance(expected, (list, tuple)) else [expected]
                expected_values = {str(value) for value in values}
                selected = [
                    record
                    for record in selected
                    if name in record and str(record[name]) in expected_values
                ]
            return selected

    def get_record(self, collection_id: str, record_id: str) -> dict[str, Any]:
        with self._lock:
            item = self._get_collection(collection_id)
            for record in item["records"]:
                if str(record[item["id_field"]]) == str(record_id):
                    return _copy(record)
            raise KeyError(record_id)

    def create_record(self, collection_id: str, record: Any) -> dict[str, Any]:
        with self._lock:
            item = self._get_collection(collection_id)
            normalized = self._normalize_records([record], item["id_field"])[0]
            existing_ids = {str(value[item["id_field"]]) for value in item["records"]}
            if str(normalized[item["id_field"]]) in existing_ids:
                if item["id_field"] not in record or record[item["id_field"]] is None:
                    next_id = self._next_numeric_id(existing_ids)
                    while str(next_id) in existing_ids:
                        next_id += 1
                    normalized[item["id_field"]] = next_id
                else:
                    raise ValueError(f"记录 ID 已存在：{normalized[item['id_field']]}")
            item["records"].append(normalized)
            return _copy(normalized)

    def update_record(
        self,
        collection_id: str,
        record_id: str,
        values: Any,
        replace: bool = False,
    ) -> dict[str, Any]:
        if not isinstance(values, dict):
            raise ValueError("请求内容必须是 JSON 对象")
        with self._lock:
            item = self._get_collection(collection_id)
            for index, current in enumerate(item["records"]):
                if str(current[item["id_field"]]) != str(record_id):
                    continue
                updated = _copy(values) if replace else {**current, **_copy(values)}
                supplied_id = updated.get(item["id_field"], record_id)
                if str(supplied_id) != str(record_id):
                    raise ValueError("不能修改记录 ID")
                updated[item["id_field"]] = current[item["id_field"]]
                normalized = self._normalize_records([updated], item["id_field"])[0]
                item["records"][index] = normalized
                return _copy(normalized)
            raise KeyError(record_id)

    def delete_record(self, collection_id: str, record_id: str) -> dict[str, Any]:
        with self._lock:
            item = self._get_collection(collection_id)
            for index, record in enumerate(item["records"]):
                if str(record[item["id_field"]]) == str(record_id):
                    return _copy(item["records"].pop(index))
            raise KeyError(record_id)

    def reset(self, collection_id: str) -> dict[str, Any]:
        with self._lock:
            item = self._get_collection(collection_id)
            item["records"] = _copy(item["initial_records"])
            return self._snapshot(item)

    def _get_collection(self, collection_id: str) -> dict[str, Any]:
        try:
            return self._collections[collection_id]
        except KeyError:
            raise KeyError(collection_id) from None


__all__ = ["StatefulCollectionStore"]
