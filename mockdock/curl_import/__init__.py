"""从 curl 命令读取 HTTP 请求定义。"""

from .parser import parse_curl

__all__ = ["parse_curl"]
