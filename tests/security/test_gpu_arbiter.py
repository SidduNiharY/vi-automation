"""Tests for TUF RTX 3060 GPU Arbiter blackout windows, NVML pre-flight, and flock (VSEC-40)."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from vi_automation.security.gpu_arbiter import (
    GPUArbiter,
    GPUBlackoutError,
    GPUBusyError,
    GPULockError,
    GPUProcessInfo,
    GPUStatsSnapshot,
    is_in_blackout_window,
)

IST = ZoneInfo("Asia/Kolkata")


class _FakeNVML:
    def __init__(self, snapshot: GPUStatsSnapshot) -> None:
        self.snapshot = snapshot

    def get_snapshot(self) -> GPUStatsSnapshot:
        return self.snapshot


@pytest.mark.parametrize(
    ("hour", "minute", "expected"),
    [
        (0, 59, False),
        (1, 0, True),  # TechRadar night blackout starts
        (3, 15, True),  # AIDE window
        (4, 59, True),
        (5, 0, False),  # TechRadar night blackout ends
        (5, 15, False),  # Primary V&I render window
        (6, 19, False),
        (6, 20, True),  # TechRadar heartbeat/briefing blackout starts
        (6, 30, True),
        (6, 44, True),
        (6, 45, False),  # Morning blackout ends
        (14, 0, False),
    ],
)
def test_blackout_window_boundaries_ist(hour: int, minute: int, expected: bool) -> None:
    dt = datetime(2026, 12, 26, hour, minute, tzinfo=IST)
    assert is_in_blackout_window(dt) is expected


def test_gpu_arbiter_blocks_during_blackout() -> None:
    idle_nvml = _FakeNVML(GPUStatsSnapshot(mem_used_mib=100, mem_total_mib=6144, util_pct=0))
    arbiter = GPUArbiter(
        nvml=idle_nvml,
        clock=lambda: datetime(2026, 12, 26, 2, 30, tzinfo=IST),
    )
    with pytest.raises(GPUBlackoutError):
        arbiter.check_preflight()


def test_gpu_arbiter_blocks_high_vram_utilization_or_foreign_pid() -> None:
    open_clock = lambda: datetime(2026, 12, 26, 5, 30, tzinfo=IST)  # noqa: E731

    high_vram = GPUArbiter(
        nvml=_FakeNVML(GPUStatsSnapshot(mem_used_mib=2200, mem_total_mib=6144, util_pct=5)),
        clock=open_clock,
    )
    with pytest.raises(GPUBusyError, match="VRAM busy"):
        high_vram.check_preflight()

    high_util = GPUArbiter(
        nvml=_FakeNVML(GPUStatsSnapshot(mem_used_mib=400, mem_total_mib=6144, util_pct=42)),
        clock=open_clock,
    )
    with pytest.raises(GPUBusyError, match="utilization busy"):
        high_util.check_preflight()

    foreign_proc = GPUArbiter(
        nvml=_FakeNVML(
            GPUStatsSnapshot(
                mem_used_mib=300,
                mem_total_mib=6144,
                util_pct=2,
                processes=(GPUProcessInfo(pid=99999, name="ollama", used_mib=300),),
            )
        ),
        clock=open_clock,
    )
    with pytest.raises(GPUBusyError, match="Foreign GPU compute"):
        foreign_proc.check_preflight()


def test_gpu_arbiter_flock_exclusivity_and_cleanup(tmp_path: Path) -> None:
    lock_path = tmp_path / "gpu.lock"
    sidecar_path = tmp_path / "gpu.lock.json"
    idle_nvml = _FakeNVML(GPUStatsSnapshot(mem_used_mib=200, mem_total_mib=6144, util_pct=3))
    open_clock = lambda: datetime(2026, 12, 26, 5, 20, tzinfo=IST)  # noqa: E731

    arbiter_a = GPUArbiter(nvml=idle_nvml, lock_path=lock_path, clock=open_clock)
    arbiter_b = GPUArbiter(nvml=idle_nvml, lock_path=lock_path, clock=open_clock)

    with arbiter_a.acquire("vi-voice") as snap:
        assert snap.mem_used_mib == 200
        assert sidecar_path.exists()
        meta = json.loads(sidecar_path.read_text(encoding="utf-8"))
        assert meta["project"] == "vi"
        assert meta["service"] == "vi-voice"

        with pytest.raises(GPULockError), arbiter_b.acquire("vi-comfyui", non_blocking=True):
            pass

    assert not sidecar_path.exists()

    # Lock is cleanly released and can be re-acquired.
    with arbiter_b.acquire("vi-comfyui") as snap_b:
        assert snap_b.util_pct == 3
