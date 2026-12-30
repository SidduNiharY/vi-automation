"""Production orchestration worker entrypoint (`python -m vi_automation.worker.main`)."""

from __future__ import annotations

import logging
import os
import signal
import time
from pathlib import Path

from sqlalchemy import text

from vi_automation.db.session import build_database_url_from_env, create_sync_engine
from vi_automation.security.disk_guard import check_disk_space
from vi_automation.settings import get_settings

logging.basicConfig(
    level=os.environ.get("VI_LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s [vi-worker] %(message)s",
)
logger = logging.getLogger("vi_automation.worker")


def main() -> int:
    stop = False

    def _handle_signal(_signum: int, _frame: object) -> None:
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    settings = get_settings()
    db_url = build_database_url_from_env()
    engine = create_sync_engine(db_url) if db_url else None
    if engine is not None:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        logger.info("Connected to PostgreSQL as %s", os.environ.get("VI_DB_USER", "vi_app"))

    disk = check_disk_space(Path("/data") if Path("/data").exists() else Path("."))
    logger.info(
        "vi-worker ready (allow_cloud_ai=%s, hf_offline=%s, free_disk_gb=%.1f)",
        settings.allow_cloud_ai,
        os.environ.get("HF_HUB_OFFLINE", "1"),
        disk.free_gb,
    )

    poll_seconds = max(5, int(os.environ.get("VI_WORKER_POLL_SECONDS", "30")))
    try:
        while not stop:
            if engine is not None:
                with engine.connect() as conn:
                    conn.execute(text("SELECT 1"))
            for _ in range(poll_seconds):
                if stop:
                    break
                time.sleep(1)
    finally:
        if engine is not None:
            engine.dispose()
        logger.info("vi-worker stopped cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
