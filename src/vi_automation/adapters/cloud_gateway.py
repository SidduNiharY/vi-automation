"""Fail-closed Tier 2 Cloud AI gateway (`python -m vi_automation.adapters.cloud_gateway`)."""

from __future__ import annotations

import logging
import os
import signal
import time

logging.basicConfig(
    level=os.environ.get("VI_LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s [vi-cloud-ai] %(message)s",
)
logger = logging.getLogger("vi_automation.adapters.cloud_gateway")


def main() -> int:
    stop = False

    def _handle_signal(_signum: int, _frame: object) -> None:
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    allow_cloud = os.environ.get("VI_ALLOW_CLOUD_AI", "false").strip().lower() == "true"
    if not allow_cloud:
        logger.info("vi-cloud-ai fail-closed (VSEC-28: VI_ALLOW_CLOUD_AI=false).")
    else:
        logger.info("vi-cloud-ai enabled (VI_ALLOW_CLOUD_AI=true).")

    try:
        while not stop:
            time.sleep(15)
    finally:
        logger.info("vi-cloud-ai stopped cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
