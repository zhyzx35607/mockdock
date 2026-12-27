#!/usr/bin/env python3
"""运行真实 CLI、管理页面和接口响应恢复冒烟。"""

import os
from pathlib import Path
import tempfile

from smoke_mockdock_first_request import main


if __name__ == "__main__":
    temporary_root = Path(os.environ.get("TMPDIR") or tempfile.gettempdir())
    os.environ.setdefault(
        "MOCKDOCK_ARTIFACT_DIR",
        str(temporary_root / "mockdock-ci-recovery-artifacts"),
    )
    raise SystemExit(main())
