"""Tests for TUF RTX 3060 GPU Arbiter blackout windows, NVML pre-flight, and flock (VSEC-40)."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from vi_automation.security.gpu_arbiter import (
    STUDIO_V2_STAGE_BUDGETS,
    GPUArbiter,
    GPUArbiterError,
    GPUBlackoutError,
    GPUBusyError,
    GPULockError,
    GPUProcessInfo,
    GPUStatsSnapshot,
    SequentialVRAMHandoff,
    StageVRAMBudget,
    VRAMBudgetExceededError,
    VRAMFlushError,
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


class _SequenceNVML:
    """Returns a scripted sequence of NVML snapshots (last item repeats)."""

    def __init__(self, snapshots: list[GPUStatsSnapshot]) -> None:
        self._snapshots = snapshots
        self.calls = 0

    def get_snapshot(self) -> GPUStatsSnapshot:
        idx = min(self.calls, len(self._snapshots) - 1)
        self.calls += 1
        return self._snapshots[idx]


def test_stage_vram_budget_enforces_5gb_ceiling() -> None:
    # Every canonical Studio V2 stage fits strictly under the 5.0 GB (5120 MiB) ceiling.
    assert len(STUDIO_V2_STAGE_BUDGETS) >= 8
    for budget in STUDIO_V2_STAGE_BUDGETS.values():
        assert budget.peak_vram_mib <= 5120

    with pytest.raises(VRAMBudgetExceededError):
        StageVRAMBudget(
            stage_id="too_big",
            service="vi-comfyui",
            backend="comfyui",
            peak_vram_mib=5600,
        )

    with pytest.raises(VRAMBudgetExceededError):
        StageVRAMBudget(
            stage_id="bad_ceiling",
            service="vi-worker",
            backend="ollama",
            peak_vram_mib=3000,
            ceiling_mib=6000,
        )


def test_sequential_vram_handoff_ollama_and_comfyui_flush_verified(tmp_path: Path) -> None:
    lock_path = tmp_path / "gpu.lock"
    open_clock = lambda: datetime(2026, 12, 26, 5, 25, tzinfo=IST)  # noqa: E731
    # Pre-flight idle -> draining poll (1200 MiB) -> flushed (180 MiB) -> stage 2 (140 MiB).
    nvml = _SequenceNVML(
        [
            GPUStatsSnapshot(mem_used_mib=220, mem_total_mib=6144, util_pct=2),
            GPUStatsSnapshot(mem_used_mib=1200, mem_total_mib=6144, util_pct=5),
            GPUStatsSnapshot(mem_used_mib=180, mem_total_mib=6144, util_pct=0),
            GPUStatsSnapshot(mem_used_mib=180, mem_total_mib=6144, util_pct=0),
            GPUStatsSnapshot(mem_used_mib=140, mem_total_mib=6144, util_pct=0),
        ]
    )
    arbiter = GPUArbiter(nvml=nvml, lock_path=lock_path, clock=open_clock)

    posted: list[tuple[str, dict[str, object]]] = []

    def fake_post(url: str, payload: dict[str, object]) -> int:
        posted.append((url, payload))
        return 200

    sleeps: list[float] = []
    handoff = SequentialVRAMHandoff(
        arbiter,
        ollama_base_url="http://127.0.0.1:11435",
        comfyui_base_url="http://vi-comfyui:8188",
        post_json=fake_post,
        sleep_fn=sleeps.append,
    )

    with handoff.run_stage(STUDIO_V2_STAGE_BUDGETS["script_qwen"]) as snap1:
        assert snap1.mem_used_mib == 220

    with handoff.run_stage(STUDIO_V2_STAGE_BUDGETS["art_z_image"]) as snap2:
        assert snap2.mem_used_mib == 180

    assert posted == [
        ("http://127.0.0.1:11435/api/generate", {"model": "qwen3.5:4b", "keep_alive": 0}),
        ("http://vi-comfyui:8188/free", {"unload_models": True, "free_memory": True}),
    ]
    assert len(sleeps) == 1  # Polled once while draining from 1200 -> 180 MiB
    assert len(handoff.history) == 2
    assert all(rec.verified_clean and rec.unload_invoked for rec in handoff.history)
    assert handoff.history[0].post_unload_used_mib == 180
    assert handoff.history[1].post_unload_used_mib == 140


def test_sequential_vram_handoff_raises_when_vram_fails_to_drain(tmp_path: Path) -> None:
    lock_path = tmp_path / "gpu.lock"
    open_clock = lambda: datetime(2026, 12, 26, 5, 30, tzinfo=IST)  # noqa: E731
    # Pre-flight idle (200 MiB), then stuck at 2400 MiB after unload.
    nvml = _SequenceNVML(
        [
            GPUStatsSnapshot(mem_used_mib=200, mem_total_mib=6144, util_pct=0),
            GPUStatsSnapshot(mem_used_mib=2400, mem_total_mib=6144, util_pct=0),
        ]
    )
    arbiter = GPUArbiter(nvml=nvml, lock_path=lock_path, clock=open_clock)

    tick = {"t": 0.0}

    def fake_mono() -> float:
        tick["t"] += 1.0
        return tick["t"]

    handoff = SequentialVRAMHandoff(
        arbiter,
        post_json=lambda _u, _p: 200,
        flush_timeout_s=2.0,
        flush_poll_interval_s=0.1,
        sleep_fn=lambda _s: None,
        monotonic_fn=fake_mono,
    )

    with (
        pytest.raises(VRAMFlushError, match="failed post-unload VRAM verification"),
        handoff.run_stage(STUDIO_V2_STAGE_BUDGETS["critic_gemma"]),
    ):
        pass

    assert len(handoff.history) == 1
    assert handoff.history[0].verified_clean is False


def test_sequential_vram_handoff_enforces_blackout_torch_cleanup_and_local_endpoints(
    tmp_path: Path,
) -> None:
    lock_path = tmp_path / "gpu.lock"
    idle_nvml = _FakeNVML(GPUStatsSnapshot(mem_used_mib=120, mem_total_mib=6144, util_pct=0))

    # Non-local unload endpoint must be refused (VSEC-05/VSEC-40).
    arbiter_open = GPUArbiter(
        nvml=idle_nvml,
        lock_path=lock_path,
        clock=lambda: datetime(2026, 12, 26, 5, 30, tzinfo=IST),
    )
    with pytest.raises(GPUArbiterError, match="non-local GPU unload endpoint"):
        SequentialVRAMHandoff(arbiter_open, ollama_base_url="https://evil.example.com")

    # Torch stage invokes torch_cleanup hook and verifies clean VRAM.
    cleaned: list[bool] = []
    handoff = SequentialVRAMHandoff(
        arbiter_open,
        torch_cleanup=lambda: cleaned.append(True),
    )
    with handoff.run_stage(STUDIO_V2_STAGE_BUDGETS["depth_cutout"]):
        pass
    assert cleaned == [True]
    assert handoff.history[-1].verified_clean is True

    # Blackout window still hard-blocks sequential stages.
    arbiter_blackout = GPUArbiter(
        nvml=idle_nvml,
        lock_path=lock_path,
        clock=lambda: datetime(2026, 12, 26, 6, 30, tzinfo=IST),
    )
    handoff_blackout = SequentialVRAMHandoff(arbiter_blackout)
    with (
        pytest.raises(GPUBlackoutError),
        handoff_blackout.run_stage(STUDIO_V2_STAGE_BUDGETS["script_qwen"]),
    ):
        pass
