"""NVMe disk-space hard guard (<25 GB stop) and 7-day temp artifact purge (G1)."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

DEFAULT_MIN_FREE_DISK_GB = 25
DEFAULT_TEMP_PURGE_DAYS = 7

# Only ephemeral/re-creatable subdirectories under data/ may ever be auto-purged.
ALLOWED_PURGE_SUBDIRS: frozenset[str] = frozenset(
    {
        "raw-media",
        "render-bundles",
        "render-out",
    }
)

# Protected creative IP & publish artifacts — never touched by automated purge.
PROTECTED_SUBDIRS: frozenset[str] = frozenset(
    {
        "approved-exports",
        "scripts",
        "storyboards",
        "brand-templates",
        "secrets",
    }
)


class InsufficientDiskSpaceError(RuntimeError):
    """Raised when free NVMe space drops below the configured hard stop threshold."""


class UnsafePurgePathError(ValueError):
    """Raised when a purge target escapes allowed ephemeral directories or uses symlinks."""


@dataclass(frozen=True)
class DiskStatus:
    """Snapshot of filesystem space relative to the minimum free-GB threshold."""

    path: Path
    total_bytes: int
    used_bytes: int
    free_bytes: int
    free_gb: float
    min_required_gb: int
    ok: bool


def check_disk_space(
    path: Path,
    *,
    min_free_gb: int = DEFAULT_MIN_FREE_DISK_GB,
    usage_fn: Callable[[Path], Any] | None = None,
    raise_on_low: bool = True,
) -> DiskStatus:
    """Check free disk space at *path* and optionally raise if below *min_free_gb*."""
    if min_free_gb < 1:
        raise ValueError("min_free_gb must be >= 1.")

    get_usage = usage_fn or shutil.disk_usage
    usage = get_usage(path)
    free_gb = usage.free / (1024**3)
    status = DiskStatus(
        path=path,
        total_bytes=int(usage.total),
        used_bytes=int(usage.used),
        free_bytes=int(usage.free),
        free_gb=round(free_gb, 2),
        min_required_gb=min_free_gb,
        ok=free_gb >= min_free_gb,
    )
    if raise_on_low and not status.ok:
        raise InsufficientDiskSpaceError(
            f"Free disk space at {path} is {status.free_gb:.2f} GB, "
            f"below hard stop threshold of {min_free_gb} GB."
        )
    return status


def purge_expired_temp_artifacts(
    data_dir: Path,
    *,
    max_age_days: int = DEFAULT_TEMP_PURGE_DAYS,
    now: datetime | None = None,
    dry_run: bool = False,
) -> list[Path]:
    """Delete files older than *max_age_days* strictly inside ALLOWED_PURGE_SUBDIRS.

    Never follows symlinks and never touches approved-exports, scripts, or secrets.
    """
    if max_age_days < 1:
        raise ValueError("max_age_days must be >= 1.")

    resolved_root = data_dir.resolve()
    current = now if now is not None else datetime.now(tz=UTC)
    if current.tzinfo is None:
        current = current.replace(tzinfo=UTC)
    cutoff_ts = (current - timedelta(days=max_age_days)).timestamp()

    purged: list[Path] = []
    for subdir_name in sorted(ALLOWED_PURGE_SUBDIRS):
        subdir = data_dir / subdir_name
        if not subdir.exists():
            continue
        if subdir.is_symlink():
            raise UnsafePurgePathError(f"Refusing to traverse symlink purge directory: {subdir}")
        if not subdir.resolve().is_relative_to(resolved_root):
            raise UnsafePurgePathError(f"Purge directory escapes data_dir: {subdir}")

        for candidate in sorted(subdir.rglob("*")):
            if candidate.is_symlink():
                # Never follow or unlink symlink targets blindly; skip safely.
                continue
            if not candidate.is_file():
                continue
            resolved_file = candidate.resolve()
            if not resolved_file.is_relative_to(resolved_root):
                raise UnsafePurgePathError(f"Candidate escapes data_dir: {candidate}")
            # Extra defense-in-depth: never allow a path containing a protected segment.
            rel_parts = candidate.relative_to(data_dir).parts
            if any(part in PROTECTED_SUBDIRS for part in rel_parts):
                raise UnsafePurgePathError(f"Protected path encountered during purge: {candidate}")

            stat_res = candidate.lstat()
            if stat_res.st_mtime < cutoff_ts:
                if not dry_run:
                    candidate.unlink()
                purged.append(candidate)

    return purged
