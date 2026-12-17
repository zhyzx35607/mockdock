#!/usr/bin/env python3
"""Compatibility entry point for the real-HTTP latency and fault smoke check."""

from __future__ import annotations

from runpy import run_path
from pathlib import Path


if __name__ == "__main__":
    run_path(
        str(Path(__file__).with_name("smoke_latency_fault_scenarios.py")),
        run_name="__main__",
    )
