"""TUF (jarvis) RTX 3060 GPU coexistence arbiter: blackouts, NVML pre-flight, flock (VSEC-40)."""

from __future__ import annotations

import fcntl
import json
import os
import time as time_mod
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, time
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx

DEFAULT_BLACKOUT_WINDOWS: tuple[tuple[str, str], ...] = (
    ("01:00", "05:00"),
    ("06:20", "06:45"),
)
DEFAULT_TIMEZONE = "Asia/Kolkata"
DEFAULT_LOCK_PATH = Path("/run/gpu-arbiter/gpu.lock")
DEFAULT_MAX_USED_MIB = 1500
DEFAULT_MAX_UTIL_PCT = 15
DEFAULT_STAGE_CEILING_MIB = 5120  # 5.0 GB strict RTX 3060 6 GB ceiling (Section 4)
DEFAULT_POST_UNLOAD_MAX_MIB = 500
DEFAULT_FLUSH_TIMEOUT_S = 15.0
DEFAULT_FLUSH_POLL_INTERVAL_S = 0.25


class GPUArbiterError(RuntimeError):
    """Base error for GPU arbitration failures."""


class GPUBlackoutError(GPUArbiterError):
    """Raised when attempting GPU work during TechRadarBrain's protected blackout windows."""


class GPUBusyError(GPUArbiterError):
    """Raised when RTX 3060 VRAM, SM utilization, or foreign compute PIDs exceed idle caps."""


class GPULockError(GPUArbiterError):
    """Raised when the host advisory flock lease is already held by another worker."""


class VRAMBudgetExceededError(GPUArbiterError):
    """Raised when a stage's declared or measured VRAM exceeds the 5.0 GB single-tenant ceiling."""


class VRAMFlushError(GPUArbiterError):
    """Raised when GPU VRAM fails to drain below the post-unload threshold (< 500 MiB)."""


@dataclass(frozen=True)
class GPUProcessInfo:
    """Compute process currently attached to the GPU."""

    pid: int
    name: str
    used_mib: int


@dataclass(frozen=True)
class GPUStatsSnapshot:
    """Point-in-time read-only NVML telemetry snapshot."""

    mem_used_mib: int
    mem_total_mib: int
    util_pct: int
    processes: tuple[GPUProcessInfo, ...] = ()


class NVMLProvider(Protocol):
    """Read-only telemetry interface for RTX 3060 pre-flight checks (never evicts Ollama)."""

    def get_snapshot(self) -> GPUStatsSnapshot: ...


class RealNVMLProvider:
    """Direct read-only NVML reader via nvidia-ml-py (optional dependency in `gpu` extra)."""

    def __init__(self, device_index: int = 0) -> None:
        self.device_index = device_index

    def get_snapshot(self) -> GPUStatsSnapshot:
        try:
            import pynvml  # type: ignore[import-not-found]
        except ImportError as exc:
            raise GPUArbiterError(
                "nvidia-ml-py (pynvml) is not installed; install the 'gpu' extra on jarvis."
            ) from exc

        pynvml.nvmlInit()
        try:
            handle = pynvml.nvmlDeviceGetHandleByIndex(self.device_index)
            mem = pynvml.nvmlDeviceGetMemoryInfo(handle)
            util = pynvml.nvmlDeviceGetUtilizationRates(handle)
            procs_raw = pynvml.nvmlDeviceGetComputeRunningProcesses(handle)
            procs: list[GPUProcessInfo] = []
            for item in procs_raw:
                used_mib = int((item.usedGpuMemory or 0) // (1024 * 1024))
                procs.append(GPUProcessInfo(pid=int(item.pid), name="compute", used_mib=used_mib))
            return GPUStatsSnapshot(
                mem_used_mib=int(mem.used // (1024 * 1024)),
                mem_total_mib=int(mem.total // (1024 * 1024)),
                util_pct=int(util.gpu),
                processes=tuple(procs),
            )
        finally:
            pynvml.nvmlShutdown()


def _parse_hhmm(value: str) -> time:
    parts = value.strip().split(":")
    if len(parts) != 2:
        raise ValueError(f"Invalid HH:MM window boundary: {value!r}")
    return time(hour=int(parts[0]), minute=int(parts[1]))


def is_in_blackout_window(
    now: datetime | None = None,
    *,
    timezone: str = DEFAULT_TIMEZONE,
    blackout_windows: tuple[tuple[str, str], ...] = DEFAULT_BLACKOUT_WINDOWS,
) -> bool:
    """Return True if *now* falls inside any TechRadarBrain GPU blackout window in *timezone*."""
    tz = ZoneInfo(timezone)
    current = now if now is not None else datetime.now(tz=UTC)
    if current.tzinfo is None:
        current = current.replace(tzinfo=tz)
    local_time = current.astimezone(tz).time().replace(second=0, microsecond=0)

    for start_str, end_str in blackout_windows:
        start_t = _parse_hhmm(start_str)
        end_t = _parse_hhmm(end_str)
        if start_t <= end_t:
            if start_t <= local_time < end_t:
                return True
        elif local_time >= start_t or local_time < end_t:
            return True
    return False


class GPUArbiter:
    """Coordinates V&I GPU jobs with TechRadarBrain via blackouts, NVML pre-flight, and flock."""

    def __init__(
        self,
        *,
        nvml: NVMLProvider | None = None,
        lock_path: Path = DEFAULT_LOCK_PATH,
        timezone: str = DEFAULT_TIMEZONE,
        blackout_windows: tuple[tuple[str, str], ...] = DEFAULT_BLACKOUT_WINDOWS,
        max_used_mib: int = DEFAULT_MAX_USED_MIB,
        max_util_pct: int = DEFAULT_MAX_UTIL_PCT,
        clock: Callable[[], datetime] | None = None,
        allowed_pids: set[int] | None = None,
    ) -> None:
        self.nvml: NVMLProvider = nvml or RealNVMLProvider()
        self.lock_path = lock_path
        self.timezone = timezone
        self.blackout_windows = blackout_windows
        self.max_used_mib = max_used_mib
        self.max_util_pct = max_util_pct
        self.clock = clock or (lambda: datetime.now(tz=UTC))
        self.allowed_pids = set(allowed_pids or ())

    def check_preflight(self) -> GPUStatsSnapshot:
        """Verify outside blackout windows AND RTX 3060 is genuinely idle (passive wait only)."""
        now = self.clock()
        if is_in_blackout_window(
            now,
            timezone=self.timezone,
            blackout_windows=self.blackout_windows,
        ):
            raise GPUBlackoutError(
                f"GPU workload blocked during TechRadarBrain blackout window ({self.timezone})."
            )

        snapshot = self.nvml.get_snapshot()
        if snapshot.mem_used_mib >= self.max_used_mib:
            raise GPUBusyError(
                f"GPU VRAM busy ({snapshot.mem_used_mib} MiB >= {self.max_used_mib} MiB limit); "
                "yield passively rather than evicting Ollama."
            )
        if snapshot.util_pct >= self.max_util_pct:
            raise GPUBusyError(
                f"GPU utilization busy ({snapshot.util_pct}% >= {self.max_util_pct}% limit)."
            )

        foreign_pids = [proc for proc in snapshot.processes if proc.pid not in self.allowed_pids]
        if foreign_pids:
            names = ", ".join(f"{p.name}({p.pid})" for p in foreign_pids)
            raise GPUBusyError(f"Foreign GPU compute process(es) active: {names}.")
        return snapshot

    @contextmanager
    def acquire(
        self,
        service: str,
        *,
        non_blocking: bool = True,
    ) -> Iterator[GPUStatsSnapshot]:
        """Run pre-flight checks and acquire the exclusive advisory flock lease."""
        snapshot = self.check_preflight()
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        sidecar_path = self.lock_path.with_suffix(self.lock_path.suffix + ".json")

        lock_flags = fcntl.LOCK_EX | (fcntl.LOCK_NB if non_blocking else 0)
        with self.lock_path.open("a+", encoding="utf-8") as lock_file:
            try:
                fcntl.flock(lock_file.fileno(), lock_flags)
            except BlockingIOError as exc:
                raise GPULockError(
                    f"GPU lock {self.lock_path} is currently held by another process."
                ) from exc

            try:
                metadata = {
                    "project": "vi",
                    "service": service,
                    "pid": os.getpid(),
                    "acquired_at": self.clock().isoformat(),
                }
                sidecar_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
                yield snapshot
            finally:
                sidecar_path.unlink(missing_ok=True)
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


@dataclass(frozen=True)
class StageVRAMBudget:
    """Single-tenant VRAM budget specification for one RTX 3060 pipeline stage."""

    stage_id: str
    service: str
    backend: str  # "ollama" | "comfyui" | "torch" | "nvenc"
    peak_vram_mib: int
    model_name: str | None = None
    ceiling_mib: int = DEFAULT_STAGE_CEILING_MIB

    def __post_init__(self) -> None:
        if not self.stage_id.strip():
            raise ValueError("stage_id must be non-empty.")
        if not self.service.strip():
            raise ValueError("service must be non-empty.")
        if self.backend not in {"ollama", "comfyui", "torch", "nvenc"}:
            raise ValueError(f"Unsupported GPU stage backend: {self.backend!r}")
        if self.peak_vram_mib < 0:
            raise ValueError("peak_vram_mib must be non-negative.")
        if self.ceiling_mib > DEFAULT_STAGE_CEILING_MIB:
            raise VRAMBudgetExceededError(
                f"Stage {self.stage_id!r} ceiling {self.ceiling_mib} MiB exceeds "
                f"RTX 3060 hard limit {DEFAULT_STAGE_CEILING_MIB} MiB (5.0 GB)."
            )
        if self.peak_vram_mib > self.ceiling_mib:
            raise VRAMBudgetExceededError(
                f"Stage {self.stage_id!r} peak {self.peak_vram_mib} MiB exceeds "
                f"ceiling {self.ceiling_mib} MiB."
            )


# Canonical RTX 3060 6 GB stage budgets from 05_Upgrades_Local_SLM_Studio_Quality.md §4.
STUDIO_V2_STAGE_BUDGETS: dict[str, StageVRAMBudget] = {
    "script_qwen": StageVRAMBudget(
        stage_id="script_qwen",
        service="vi-worker",
        backend="ollama",
        peak_vram_mib=3482,
        model_name="qwen3.5:4b",
    ),
    "critic_gemma": StageVRAMBudget(
        stage_id="critic_gemma",
        service="vi-worker",
        backend="ollama",
        peak_vram_mib=3891,
        model_name="gemma4:e2b-it-qat",
    ),
    "voice_expressive": StageVRAMBudget(
        stage_id="voice_expressive",
        service="vi-voice",
        backend="torch",
        peak_vram_mib=2253,
        model_name="Fun-CosyVoice3-0.5B-2512",
    ),
    "art_z_image": StageVRAMBudget(
        stage_id="art_z_image",
        service="vi-comfyui",
        backend="comfyui",
        peak_vram_mib=4915,
        model_name="Z-Image-Turbo-Q4_K_M",
    ),
    "depth_cutout": StageVRAMBudget(
        stage_id="depth_cutout",
        service="vi-comfyui",
        backend="torch",
        peak_vram_mib=410,
        model_name="Depth-Anything-V2-Small",
    ),
    "music_acestep": StageVRAMBudget(
        stage_id="music_acestep",
        service="vi-voice",
        backend="torch",
        peak_vram_mib=3686,
        model_name="ACE-Step-1.5-2B",
    ),
    "render_nvenc": StageVRAMBudget(
        stage_id="render_nvenc",
        service="vi-renderer",
        backend="nvenc",
        peak_vram_mib=819,
        model_name="h264_nvenc",
    ),
    "vlm_critic": StageVRAMBudget(
        stage_id="vlm_critic",
        service="vi-worker",
        backend="ollama",
        peak_vram_mib=3686,
        model_name="qwen3.5:4b",
    ),
}


@dataclass(frozen=True)
class StageHandoffRecord:
    """Audit record emitted after each SequentialVRAMHandoff stage completes."""

    stage_id: str
    backend: str
    model_name: str | None
    pre_used_mib: int
    post_unload_used_mib: int
    unload_invoked: bool
    verified_clean: bool


UnloadHookFn = Callable[[StageVRAMBudget], None]
PostJSONFn = Callable[[str, dict[str, Any]], int]


def _validate_local_endpoint(url: str) -> str:
    """Ensure unload endpoints stay strictly loopback or internal Docker service hosts."""
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise GPUArbiterError(f"Invalid GPU unload endpoint URL: {url!r}")
    host = parsed.hostname.lower()
    allowed_hosts = {"127.0.0.1", "localhost", "::1", "vi-comfyui", "vi-ollama", "ollama-guard"}
    if host not in allowed_hosts and not host.startswith("10.250.20."):
        raise GPUArbiterError(
            f"Refusing non-local GPU unload endpoint host {host!r} (VSEC-05/VSEC-40)."
        )
    return url.rstrip("/")


def _default_post_json(url: str, payload: dict[str, Any]) -> int:
    with httpx.Client(timeout=15.0) as client:
        resp = client.post(url, json=payload)
        resp.raise_for_status()
        return int(resp.status_code)


class SequentialVRAMHandoff:
    """Enforces single-tenant <= 5.0 GB RTX 3060 stages with explicit VRAM flush verification.

    Wraps ``GPUArbiter`` (blackout windows + NVML pre-flight + host ``flock``) and guarantees:
    1. Only one V&I stage executes on the RTX 3060 at a time, bounded to <= 5.0 GB peak VRAM.
    2. On stage exit, explicitly unloads the active V&I model:
       - ``ollama`` -> ``POST <ollama_url>/api/generate {"model": ..., "keep_alive": 0}``
         (ONLY for the V&I model loaded by this stage — never actively evicts TechRadar models).
       - ``comfyui`` -> ``POST <comfyui_url>/free {"unload_models": true, "free_memory": true}``.
       - ``torch`` -> invokes optional ``torch_empty_cache`` hook.
    3. Polls NVML after unload until ``mem_used_mib < post_unload_max_mib`` (default ``500 MiB``),
       raising ``VRAMFlushError`` if VRAM fails to drain before the next stage can proceed.
    """

    def __init__(
        self,
        arbiter: GPUArbiter,
        *,
        ollama_base_url: str = "http://127.0.0.1:11435",
        comfyui_base_url: str = "http://vi-comfyui:8188",
        post_unload_max_mib: int = DEFAULT_POST_UNLOAD_MAX_MIB,
        flush_timeout_s: float = DEFAULT_FLUSH_TIMEOUT_S,
        flush_poll_interval_s: float = DEFAULT_FLUSH_POLL_INTERVAL_S,
        post_json: PostJSONFn | None = None,
        torch_cleanup: Callable[[], None] | None = None,
        sleep_fn: Callable[[float], None] | None = None,
        monotonic_fn: Callable[[], float] | None = None,
    ) -> None:
        if post_unload_max_mib < 0:
            raise ValueError("post_unload_max_mib must be non-negative.")
        self.arbiter = arbiter
        self.ollama_base_url = _validate_local_endpoint(ollama_base_url)
        self.comfyui_base_url = _validate_local_endpoint(comfyui_base_url)
        self.post_unload_max_mib = post_unload_max_mib
        self.flush_timeout_s = flush_timeout_s
        self.flush_poll_interval_s = flush_poll_interval_s
        self._post_json: PostJSONFn = post_json or _default_post_json
        self._torch_cleanup = torch_cleanup
        self._sleep = sleep_fn or time_mod.sleep
        self._monotonic = monotonic_fn or time_mod.monotonic
        self.history: list[StageHandoffRecord] = []

    def unload_stage(self, budget: StageVRAMBudget) -> bool:
        """Send backend-specific unload command to release VRAM immediately."""
        if budget.backend == "ollama":
            if not budget.model_name:
                raise GPUArbiterError(
                    f"Ollama stage {budget.stage_id!r} requires model_name for keep_alive: 0."
                )
            self._post_json(
                f"{self.ollama_base_url}/api/generate",
                {"model": budget.model_name, "keep_alive": 0},
            )
            return True
        if budget.backend == "comfyui":
            self._post_json(
                f"{self.comfyui_base_url}/free",
                {"unload_models": True, "free_memory": True},
            )
            return True
        if budget.backend == "torch":
            if self._torch_cleanup is not None:
                self._torch_cleanup()
                return True
            return False
        # nvenc frees its CUDA context automatically when ffmpeg exits.
        return False

    def verify_vram_flushed(self, stage_id: str) -> GPUStatsSnapshot:
        """Poll NVML until VRAM drops below post_unload_max_mib (< 500 MiB) or raise."""
        deadline = self._monotonic() + self.flush_timeout_s
        last_snap = self.arbiter.nvml.get_snapshot()
        while last_snap.mem_used_mib >= self.post_unload_max_mib:
            if self._monotonic() >= deadline:
                raise VRAMFlushError(
                    f"Stage {stage_id!r} failed post-unload VRAM verification: "
                    f"{last_snap.mem_used_mib} MiB >= {self.post_unload_max_mib} MiB "
                    f"after {self.flush_timeout_s:.1f}s."
                )
            self._sleep(self.flush_poll_interval_s)
            last_snap = self.arbiter.nvml.get_snapshot()
        return last_snap

    @contextmanager
    def run_stage(
        self,
        budget: StageVRAMBudget,
        *,
        non_blocking: bool = True,
        verify_flush: bool = True,
    ) -> Iterator[GPUStatsSnapshot]:
        """Acquire GPU lock for one <= 5.0 GB stage, unload on exit, and verify NVML < 500 MiB."""
        if budget.peak_vram_mib > DEFAULT_STAGE_CEILING_MIB:
            raise VRAMBudgetExceededError(
                f"Stage {budget.stage_id!r} exceeds 5.0 GB ceiling ({budget.peak_vram_mib} MiB)."
            )

        with self.arbiter.acquire(budget.service, non_blocking=non_blocking) as pre_snap:
            if pre_snap.mem_total_mib > 0 and budget.peak_vram_mib > pre_snap.mem_total_mib:
                raise VRAMBudgetExceededError(
                    f"Stage {budget.stage_id!r} peak {budget.peak_vram_mib} MiB exceeds "
                    f"GPU total VRAM {pre_snap.mem_total_mib} MiB."
                )
            unload_invoked = False
            post_snap: GPUStatsSnapshot | None = None
            verified = False
            stage_error: BaseException | None = None
            try:
                yield pre_snap
            except BaseException as exc:
                stage_error = exc
                raise
            finally:
                try:
                    unload_invoked = self.unload_stage(budget)
                    if verify_flush:
                        post_snap = self.verify_vram_flushed(budget.stage_id)
                        verified = True
                    else:
                        post_snap = self.arbiter.nvml.get_snapshot()
                        verified = post_snap.mem_used_mib < self.post_unload_max_mib
                except Exception:
                    if stage_error is None:
                        raise
                finally:
                    self.history.append(
                        StageHandoffRecord(
                            stage_id=budget.stage_id,
                            backend=budget.backend,
                            model_name=budget.model_name,
                            pre_used_mib=pre_snap.mem_used_mib,
                            post_unload_used_mib=(
                                post_snap.mem_used_mib
                                if post_snap is not None
                                else pre_snap.mem_used_mib
                            ),
                            unload_invoked=unload_invoked,
                            verified_clean=verified,
                        )
                    )
