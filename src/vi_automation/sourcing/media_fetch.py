"""Commercial-safe media sourcing worker (`python -m vi_automation.sourcing.media_fetch`)."""

from __future__ import annotations

import logging
import os
import signal
import time
from pathlib import Path

from sqlalchemy import text

from vi_automation.db.session import build_database_url_from_env, create_sync_engine

logging.basicConfig(
    level=os.environ.get("VI_LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s [vi-media-fetch] %(message)s",
)
logger = logging.getLogger("vi_automation.sourcing.media_fetch")


def _count_allowlist_entries(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(
        1
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    )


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

    allow_count = _count_allowlist_entries(Path("/etc/squid/allow_media.txt"))
    logger.info(
        "vi-media-fetch ready (proxy=%s, allow_media=%d domains)",
        os.environ.get("HTTPS_PROXY", "unset"),
        allow_count,
    )

    poll_seconds = max(15, int(os.environ.get("VI_MEDIA_POLL_SECONDS", "300")))
    try:
        while not stop:
            for _ in range(poll_seconds):
                if stop:
                    break
                time.sleep(1)
    finally:
        if engine is not None:
            engine.dispose()
        logger.info("vi-media-fetch stopped cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
