"""OpenAPI 文档读取。支持 JSON，以及安装 PyYAML 后的 YAML。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class OpenAPILoadError(ValueError):
    """OpenAPI 文档无法读取或结构无效。"""


def load_openapi(path: str | Path) -> dict[str, Any]:
    """读取 JSON/YAML 格式的 OpenAPI 文档并检查顶层结构。"""
    document_path = Path(path)
    try:
        source = document_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise OpenAPILoadError(f"无法读取文档 {document_path}: {exc}") from exc

    try:
        document = json.loads(source)
    except json.JSONDecodeError:
        try:
            import yaml
        except ImportError as exc:
            raise OpenAPILoadError(
                "该文档不是 JSON。读取 YAML 需要安装 PyYAML：python -m pip install -r requirements.txt"
            ) from exc
        try:
            document = yaml.safe_load(source)
        except yaml.YAMLError as exc:
            raise OpenAPILoadError(f"无法解析 OpenAPI 文档 {document_path}: {exc}") from exc

    if not isinstance(document, dict):
        raise OpenAPILoadError("OpenAPI 文档顶层必须是对象")
    if not isinstance(document.get("paths", {}), dict):
        raise OpenAPILoadError("OpenAPI 文档的 paths 必须是对象")
    return document
