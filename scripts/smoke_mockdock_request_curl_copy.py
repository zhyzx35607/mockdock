#!/usr/bin/env python3
"""Run the request cURL copy smoke test."""

from pathlib import Path
import runpy


if __name__ == "__main__":
    runpy.run_path(
        str(Path(__file__).with_name("smoke_request_curl_copy.py")),
        run_name="__main__",
    )
