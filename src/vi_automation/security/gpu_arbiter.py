"""TUF (jarvis) RTX 3060 GPU coexistence arbiter: blackouts, NVML pre-flight, flock (VSEC-40)."""

from __future__ import annotations

import fcntl
import json
import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, time
from pathlib import Path
from typing import Protocol
from zoneinfo import ZoneInfo

DEFAULT_BLACKOUT_WINDOWS: tuple[tuple[str, str], ...] = (
    ("01:00", "05:00"),
    ("06:20", "06:45"),
)
DEFAULT_TIMEZONE = "Asia/Kolkata"
DEFAULT_LOCK_PATH = Path("/run/gpu-arbiter/gpu.lock")
DEFAULT_MAX_USED_MIB = 1500
DEFAULT_MAX_UTIL_PCT = 15


class GPUArbiterError(RuntimeError):
    """Base error for GPU arbitration failures."""


class GPUBlackoutError(GPUArbiterError):
    """Raised when attempting GPU work during TechRadarBrain's protected blackout windows."""


class GPUBusyError(GPUArbiterError):
    """Raised when RTX 3060 VRAM, SM utilization, or foreign compute PIDs exceed idle caps."""


class GPULockError(GPUArbiterError):
    """Raised when the host advisory flock lease is already held by another worker."""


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
