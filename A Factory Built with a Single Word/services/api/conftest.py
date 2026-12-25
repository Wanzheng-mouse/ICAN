"""Pytest configuration for the API service (M8, 2026-07-26).

Goals:
- Isolate the test run from the developer's **active** ``ican.db`` so tests
  never contend with a running backend process and never pollute the real
  database (the previous behaviour ran against ``sqlite:///./ican.db``).
- Use a throwaway temp SQLite file cleaned up at interpreter exit.
- Mirror the dev affordance of exposing the reset token during tests.
- Also isolate upload / log directories and refuse to run against a real DB.

This module is imported by pytest **before** any ``app.*`` module, so setting
``ICAN_DATABASE_URL`` here takes effect before ``app.core.config.settings`` is
first instantiated.
"""
from __future__ import annotations

import atexit
import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False, prefix="ican-test-")
_tmp.close()

# 正式业务库保护（P0-1）：任何指向真实 ican.db 的配置都不允许跑测试
_configured = os.environ.get("ICAN_DATABASE_URL", "").replace("\\", "/").lower()
if "ican.db" in _configured and "test" not in _configured:
    sys.stderr.write(
        "Refusing to run pytest: ICAN_DATABASE_URL points at the production database "
        f"({_configured}). Set it to a temporary database first.\n"
    )
    raise SystemExit(1)

os.environ["ICAN_DATABASE_URL"] = f"sqlite:///{_tmp.name}"
os.environ["ICAN_EXPOSE_RESET_TOKEN"] = "true"

# 测试期间放宽容限流（全量测试单进程内大量登录，避免 RATE_LIMITED 误伤）
os.environ.setdefault("ICAN_AUTH_RATE_LIMIT_PER_MINUTE", "10000")
os.environ.setdefault("ICAN_RATE_LIMIT_PER_MINUTE", "100000")

# 上传目录隔离：测试期间的文件永不落业务 uploads/
_tmp_upload = tempfile.mkdtemp(prefix="ican-test-uploads-")
os.environ["ICAN_UPLOAD_DIR"] = _tmp_upload
if not os.environ.get("ICAN_LOG_DIR"):
    os.environ["ICAN_LOG_DIR"] = tempfile.mkdtemp(prefix="ican-test-logs-")


def _cleanup_temp_db() -> None:
    try:
        os.unlink(_tmp.name)
    except OSError:
        pass
    try:
        import shutil

        shutil.rmtree(_tmp_upload, ignore_errors=True)
    except OSError:
        pass


atexit.register(_cleanup_temp_db)
