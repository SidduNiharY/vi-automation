"""No-network Intake Gateway parser worker (`python -m vi_automation.intake.worker`)."""

from __future__ import annotations

import logging
import os
import signal
import time
from pathlib import Path

logging.basicConfig(
    level=os.environ.get("VI_LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s [vi-intake-parser] %(message)s",
)
logger = logging.getLogger("vi_automation.intake.worker")


def main() -> int:
    stop = False

    def _handle_signal(_signum: int, _frame: object) -> None:
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    clamav_sock = Path(os.environ.get("VI_CLAMAV_SOCKET", "/run/clamav/clamd.sock"))
    logger.info(
        "vi-intake-parser ready (network_mode=none, clamav_sock=%s, exists=%s)",
        clamav_sock,
        clamav_sock.exists(),
    )

    poll_seconds = max(5, int(os.environ.get("VI_INTAKE_POLL_SECONDS", "15")))
    try:
        while not stop:
            for _ in range(poll_seconds):
                if stop:
                    break
                time.sleep(1)
    finally:
        logger.info("vi-intake-parser stopped cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
