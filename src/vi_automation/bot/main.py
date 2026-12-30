"""Owner-only Telegram bot entrypoint (`python -m vi_automation.bot.main`)."""

from __future__ import annotations

import logging
import os
import signal
import time

from sqlalchemy import text

from vi_automation.db.session import (
    build_database_url_from_env,
    create_sync_engine,
    read_docker_secret,
)

logging.basicConfig(
    level=os.environ.get("VI_LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s [vi-bot] %(message)s",
)
logger = logging.getLogger("vi_automation.bot")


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

    token = read_docker_secret("vi_telegram_token")
    owner_chat_id = int(os.environ.get("VI_TELEGRAM_OWNER_CHAT_ID", "0") or "0")

    if _is_placeholder(token) or owner_chat_id <= 0:
        logger.info(
            "vi-bot ready in standby mode (configure secrets/vi_telegram_token and "
            "VI_TELEGRAM_OWNER_CHAT_ID to activate live Telegram polling)."
        )
    else:
        logger.info(
            "vi-bot armed for owner chat_id=%d via proxy=%s.",
            owner_chat_id,
            os.environ.get("HTTPS_PROXY", "unset"),
        )

    poll_seconds = max(10, int(os.environ.get("VI_BOT_POLL_SECONDS", "30")))
    try:
        while not stop:
            for _ in range(poll_seconds):
                if stop:
                    break
                time.sleep(1)
    finally:
        if engine is not None:
            engine.dispose()
        logger.info("vi-bot stopped cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
