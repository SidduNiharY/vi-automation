"""Opt-in GPU local generation worker (`python -m vi_automation.media.comfyui_worker`)."""

from __future__ import annotations

import logging
import os
import signal
import time
from pathlib import Path

logging.basicConfig(
    level=os.environ.get("VI_LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s [vi-comfyui] %(message)s",
)
logger = logging.getLogger("vi_automation.media.comfyui_worker")


def main() -> int:
    stop = False

    def _handle_signal(_signum: int, _frame: object) -> None:
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    if os.environ.get("HF_HUB_OFFLINE") != "1":
        logger.error("VSEC-19 violation: vi-comfyui requires HF_HUB_OFFLINE=1")
        return 1

    logger.info(
        "vi-comfyui ready (gpu_arbiter_exists=%s, models_dir_exists=%s)",
        Path("/run/gpu-arbiter").exists(),
        Path("/opt/models").exists(),
    )

    poll_seconds = max(10, int(os.environ.get("VI_COMFYUI_POLL_SECONDS", "30")))
    try:
        while not stop:
            for _ in range(poll_seconds):
                if stop:
                    break
                time.sleep(1)
    finally:
        logger.info("vi-comfyui stopped cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
