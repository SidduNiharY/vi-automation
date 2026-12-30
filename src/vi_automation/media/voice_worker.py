"""Offline voice synthesis & alignment worker (`python -m vi_automation.media.voice_worker`)."""

from __future__ import annotations

import logging
import os
import signal
import time
from pathlib import Path

logging.basicConfig(
    level=os.environ.get("VI_LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s [vi-voice] %(message)s",
)
logger = logging.getLogger("vi_automation.media.voice_worker")


def main() -> int:
    stop = False

    def _handle_signal(_signum: int, _frame: object) -> None:
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    if os.environ.get("HF_HUB_OFFLINE") != "1":
        logger.error("VSEC-19 violation: vi-voice requires HF_HUB_OFFLINE=1")
        return 1

    models_dir = Path("/opt/models")
    logger.info(
        "vi-voice ready (hf_offline=1, models_dir_exists=%s, voice_out_exists=%s)",
        models_dir.exists(),
        Path("/data/voice-out").exists(),
    )

    poll_seconds = max(5, int(os.environ.get("VI_VOICE_POLL_SECONDS", "20")))
    try:
        while not stop:
            for _ in range(poll_seconds):
                if stop:
                    break
                time.sleep(1)
    finally:
        logger.info("vi-voice stopped cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
