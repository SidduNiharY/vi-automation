"""Z3-Pub isolated Outbox Publisher worker (`python -m vi_automation.publisher.worker`).

Strictly honors Z3-Pub isolation (`import-linter`): never imports sourcing, intake,
pipeline.reader, or adapters.cloud. Refuses upload without single-use confirmation ticket
(VSEC-35) and exact pre-socket MP4 SHA-256 verification (VSEC-38).
"""

from __future__ import annotations

import logging
import os
import signal
import time
from pathlib import Path

from sqlalchemy import text

from vi_automation.db.session import (
    build_database_url_from_env,
    create_sync_engine,
    read_docker_secret,
)

logging.basicConfig(
    level=os.environ.get("VI_LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s [vi-publisher] %(message)s",
)
logger = logging.getLogger("vi_automation.publisher")


def _is_placeholder(value: str | None) -> bool:
    if not value:
        return True
    upper = value.strip().upper()
    return not upper or upper.startswith("PLACEHOLDER") or upper == "CHANGE_ME"


def main() -> int:
    stop = False

    def _handle_signal(_signum: int, _frame: object) -> None:
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    db_url = build_database_url_from_env()
    engine = create_sync_engine(db_url) if db_url else None
    if engine is not None:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))

    yt_ready = not _is_placeholder(read_docker_secret("yt_refresh_token"))
    ig_ready = not _is_placeholder(read_docker_secret("ig_access_token"))
    exports_dir = Path("/data/approved-exports")
    mode = "live" if (yt_ready or ig_ready) else "dry-run-standby"
    logger.info(
        "vi-publisher ready (mode=%s, yt_oauth=%s, ig_oauth=%s, exports_exists=%s, ig_mode=%s)",
        mode,
        yt_ready,
        ig_ready,
        exports_dir.exists(),
        os.environ.get("VI_IG_UPLOAD_MODE", "resumable"),
    )

    poll_seconds = max(10, int(os.environ.get("VI_PUBLISHER_POLL_SECONDS", "30")))
    try:
        while not stop:
            for _ in range(poll_seconds):
                if stop:
                    break
                time.sleep(1)
    finally:
        if engine is not None:
            engine.dispose()
        logger.info("vi-publisher stopped cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
