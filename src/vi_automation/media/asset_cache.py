"""U21 Content-addressed immutable NVMe Asset Cache with hardlink materialization & semantic reuse.

Layout:
    <cache_root>/<sha256[:2]>/<sha256>.<ext>  (mode 0444 read-only, atomic temp->fsync->replace)
    <cache_root>/index.json                   (metadata aligned with `vi.reusable_media_assets`)

Guardrails:
- Hard cap of 8.0 GB (`DEFAULT_ASSET_CACHE_MAX_GB`) with LRU eviction protecting `is_pinned=True`
  entries (canon character sheets, 3D `.glb` props, CC0 foley bank).
- Zero-copy `os.link` hardlinking into render bundles with automatic fallback copy on cross-device
  (`EXDEV`) or filesystem link failure.
- Semantic reuse lookup (`cosine >= 0.86`) strictly enforcing 5-episode anti-template cooldown
  and `VSEC-39` `commercial_cleared=True` + approved commercial license verification.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import math
import os
import re
import shutil
import tempfile
import time
from collections.abc import Callable, Collection, Sequence
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from vi_automation.compliance.licenses import BannedLicenseError, validate_model_license

DEFAULT_ASSET_CACHE_MAX_GB = 8.0
DEFAULT_SEMANTIC_MIN_COSINE = 0.86
DEFAULT_COOLDOWN_EPISODES = 5
PINNED_DEFAULT_ASSET_KINDS: frozenset[str] = frozenset({"character_sheet", "glb_3d", "foley_sfx"})

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_SAFE_EXT_RE = re.compile(r"^[a-z0-9]{1,10}$")


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """Compute exact cosine similarity between two equal-length float vectors."""
    if len(vec_a) != len(vec_b):
        raise ValueError(f"Embedding dimension mismatch: {len(vec_a)} != {len(vec_b)}")
    if not vec_a:
        return 0.0
    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for a, b in zip(vec_a, vec_b, strict=True):
        fa = float(a)
        fb = float(b)
        dot += fa * fb
        norm_a += fa * fa
        norm_b += fb * fb
    denom = math.sqrt(norm_a) * math.sqrt(norm_b)
    if denom <= 0.0:
        return 0.0
    return max(-1.0, min(1.0, dot / denom))


def _sanitize_ext(ext: str) -> str:
    cleaned = ext.strip().lower().lstrip(".")
    if not _SAFE_EXT_RE.match(cleaned):
        raise ValueError(f"Invalid asset cache extension: {ext!r}")
    return cleaned


def _validate_sha256(digest: str) -> str:
    cleaned = digest.strip().lower()
    if not _SHA256_RE.match(cleaned):
        raise ValueError(f"Invalid SHA-256 digest: {digest!r}")
    return cleaned


def _atomic_write_bytes(dest: Path, data: bytes, *, mode: int | None = None) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".vi-cache-", suffix=".tmp", dir=str(dest.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if mode is not None:
            os.chmod(tmp_path, mode)
        os.replace(tmp_path, dest)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


class CachedAssetEntry(BaseModel):
    """Metadata entry mirroring `vi.reusable_media_assets` for local NVMe cache tracking."""

    model_config = ConfigDict(extra="forbid")

    sha256: str = Field(min_length=64, max_length=64)
    asset_kind: str = Field(min_length=1)
    cache_rel_path: str = Field(min_length=5)
    size_bytes: int = Field(ge=0)
    license_code: str = Field(min_length=1)
    commercial_cleared: bool = True
    is_pinned: bool = False
    reuse_count: int = Field(default=0, ge=0)
    last_used_episode_num: int | None = Field(default=None, ge=0)
    last_used_episode_id: str | None = None
    last_accessed_ts: float = Field(default_factory=time.time)
    embedding: list[float] | None = None
    source_name: str = Field(default="local-asset", min_length=1)
    source_url: str | None = None
    prompt_or_caption: str = ""
    tags: list[str] = Field(default_factory=list)

    @field_validator("sha256")
    @classmethod
    def _check_sha256(cls, value: str) -> str:
        return _validate_sha256(value)


class SemanticMatchResult(BaseModel):
    """Result of a cleared semantic reuse hit from `AssetCacheManager.find_semantic_match()`."""

    model_config = ConfigDict(extra="forbid")

    entry: CachedAssetEntry
    cache_path: str
    cosine_similarity: float = Field(ge=-1.0, le=1.0)


class EvictionReport(BaseModel):
    """Summary of LRU eviction respecting `is_pinned=True` asset protection."""

    model_config = ConfigDict(extra="forbid")

    evicted_sha256s: list[str] = Field(default_factory=list)
    reclaimed_bytes: int = Field(default=0, ge=0)
    remaining_bytes: int = Field(default=0, ge=0)
    pinned_protected_count: int = Field(default=0, ge=0)


class AssetCacheManager:
    """Content-addressed `0444` immutable NVMe cache (`data/asset-cache/<sha[:2]>/<sha>.<ext>`)."""

    def __init__(
        self,
        cache_root: Path,
        *,
        max_gb: float = DEFAULT_ASSET_CACHE_MAX_GB,
        max_bytes: int | None = None,
        index_filename: str = "index.json",
    ) -> None:
        if max_bytes is not None:
            if max_bytes <= 0:
                raise ValueError("max_bytes must be positive")
            self.max_bytes = int(max_bytes)
        else:
            if max_gb <= 0.0:
                raise ValueError("max_gb must be positive")
            self.max_bytes = int(max_gb * (1024**3))

        self.cache_root = cache_root.resolve()
        self.cache_root.mkdir(parents=True, exist_ok=True)
        self._index_path = self.cache_root / index_filename
        self._entries: dict[str, CachedAssetEntry] = {}
        self._load_index()

    def _load_index(self) -> None:
        if not self._index_path.exists():
            self._entries = {}
            return
        raw = json.loads(self._index_path.read_text(encoding="utf-8"))
        items = raw.get("assets", {}) if isinstance(raw, dict) else {}
        loaded: dict[str, CachedAssetEntry] = {}
        for digest, record in items.items():
            entry = CachedAssetEntry.model_validate(record)
            loaded[digest] = entry
        self._entries = loaded

    def _save_index(self) -> None:
        payload = {
            "schema_version": "1.0",
            "max_bytes": self.max_bytes,
            "assets": {
                digest: entry.model_dump(mode="json")
                for digest, entry in sorted(self._entries.items())
            },
        }
        encoded = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
        _atomic_write_bytes(self._index_path, encoded, mode=0o644)

    def rel_path_for(self, sha256: str, ext: str) -> Path:
        """Compute canonical relative shard path `<sha256[:2]>/<sha256>.<ext>`."""
        digest = _validate_sha256(sha256)
        safe_ext = _sanitize_ext(ext)
        return Path(digest[:2]) / f"{digest}.{safe_ext}"

    def abs_path_for(self, cache_rel_path: str | Path) -> Path:
        """Resolve a relative cache path strictly inside `cache_root` (blocks traversal)."""
        candidate = (self.cache_root / Path(cache_rel_path)).resolve()
        if not candidate.is_relative_to(self.cache_root):
            raise ValueError(f"Path traversal outside asset cache rejected: {cache_rel_path!r}")
        return candidate

    def get(self, sha256: str) -> CachedAssetEntry | None:
        return self._entries.get(_validate_sha256(sha256))

    def total_bytes(self) -> int:
        return sum(entry.size_bytes for entry in self._entries.values())

    def put_bytes(
        self,
        data: bytes,
        *,
        ext: str,
        asset_kind: str,
        license_code: str,
        commercial_cleared: bool = True,
        is_pinned: bool | None = None,
        embedding: Sequence[float] | None = None,
        source_name: str = "local-asset",
        source_url: str | None = None,
        prompt_or_caption: str = "",
        tags: Sequence[str] = (),
        episode_num: int | None = None,
        episode_id: str | None = None,
        accessed_ts: float | None = None,
        auto_evict: bool = True,
    ) -> CachedAssetEntry:
        """Store immutable `0444` content-addressed bytes atomically (temp -> fsync -> replace)."""
        digest = hashlib.sha256(data).hexdigest()
        rel_path = self.rel_path_for(digest, ext)
        final_path = self.abs_path_for(rel_path)

        if not final_path.exists():
            _atomic_write_bytes(final_path, data, mode=0o444)

        resolved_pin = (
            bool(is_pinned) if is_pinned is not None else (asset_kind in PINNED_DEFAULT_ASSET_KINDS)
        )
        now_ts = float(accessed_ts) if accessed_ts is not None else time.time()

        existing = self._entries.get(digest)
        entry = CachedAssetEntry(
            sha256=digest,
            asset_kind=asset_kind,
            cache_rel_path=rel_path.as_posix(),
            size_bytes=len(data),
            license_code=license_code,
            commercial_cleared=commercial_cleared,
            is_pinned=existing.is_pinned or resolved_pin if existing else resolved_pin,
            reuse_count=existing.reuse_count if existing else 0,
            last_used_episode_num=(
                episode_num
                if episode_num is not None
                else (existing.last_used_episode_num if existing else None)
            ),
            last_used_episode_id=(
                episode_id
                if episode_id is not None
                else (existing.last_used_episode_id if existing else None)
            ),
            last_accessed_ts=now_ts,
            embedding=(
                [float(v) for v in embedding]
                if embedding is not None
                else (existing.embedding if existing else None)
            ),
            source_name=source_name,
            source_url=source_url
            if source_url is not None
            else (existing.source_url if existing else None),
            prompt_or_caption=prompt_or_caption or (existing.prompt_or_caption if existing else ""),
            tags=list(tags) if tags else (list(existing.tags) if existing else []),
        )
        self._entries[digest] = entry
        if auto_evict:
            self.evict_lru()
        else:
            self._save_index()
        return self._entries.get(digest, entry)

    def put_file(
        self,
        source_path: Path,
        *,
        asset_kind: str,
        license_code: str,
        ext: str | None = None,
        commercial_cleared: bool = True,
        is_pinned: bool | None = None,
        embedding: Sequence[float] | None = None,
        source_name: str = "local-asset",
        source_url: str | None = None,
        prompt_or_caption: str = "",
        tags: Sequence[str] = (),
        episode_num: int | None = None,
        episode_id: str | None = None,
        accessed_ts: float | None = None,
        auto_evict: bool = True,
    ) -> CachedAssetEntry:
        """Ingest a file from disk into the immutable content-addressed cache."""
        resolved_ext = ext if ext is not None else source_path.suffix.lstrip(".")
        return self.put_bytes(
            source_path.read_bytes(),
            ext=resolved_ext,
            asset_kind=asset_kind,
            license_code=license_code,
            commercial_cleared=commercial_cleared,
            is_pinned=is_pinned,
            embedding=embedding,
            source_name=source_name,
            source_url=source_url,
            prompt_or_caption=prompt_or_caption,
            tags=tags,
            episode_num=episode_num,
            episode_id=episode_id,
            accessed_ts=accessed_ts,
            auto_evict=auto_evict,
        )

    def materialize_into_bundle(
        self,
        sha256: str,
        dest_path: Path,
        *,
        episode_num: int | None = None,
        episode_id: str | None = None,
        link_fn: Callable[[Path, Path], None] | None = None,
    ) -> tuple[Path, Literal["hardlink", "copy"]]:
        """Materialize a cached asset into a render bundle via `os.link` (fallback copy)."""
        digest = _validate_sha256(sha256)
        entry = self._entries.get(digest)
        if entry is None:
            raise FileNotFoundError(f"Asset {digest} not found in cache index")

        cached_path = self.abs_path_for(entry.cache_rel_path)
        if not cached_path.exists():
            raise FileNotFoundError(f"Cached asset file missing on disk: {cached_path}")

        dest_path.parent.mkdir(parents=True, exist_ok=True)
        if dest_path.exists() or dest_path.is_symlink():
            dest_path.unlink()

        linker = link_fn or os.link
        mode: Literal["hardlink", "copy"]
        try:
            linker(cached_path, dest_path)
            mode = "hardlink"
        except OSError:
            fd, tmp_name = tempfile.mkstemp(
                prefix=".vi-bundle-", suffix=".tmp", dir=str(dest_path.parent)
            )
            os.close(fd)
            tmp_path = Path(tmp_name)
            try:
                shutil.copyfile(cached_path, tmp_path)
                os.chmod(tmp_path, 0o444)
                os.replace(tmp_path, dest_path)
            except Exception:
                tmp_path.unlink(missing_ok=True)
                raise
            mode = "copy"

        self._entries[digest] = entry.model_copy(
            update={
                "reuse_count": entry.reuse_count + 1,
                "last_accessed_ts": time.time(),
                "last_used_episode_num": (
                    episode_num if episode_num is not None else entry.last_used_episode_num
                ),
                "last_used_episode_id": (
                    episode_id if episode_id is not None else entry.last_used_episode_id
                ),
            }
        )
        self._save_index()
        return dest_path, mode

    def evict_lru(self) -> EvictionReport:
        """Evict oldest unpinned entries until cache size <= `max_bytes`; protect `is_pinned`."""
        total = self.total_bytes()
        evicted: list[str] = []
        reclaimed = 0

        if total > self.max_bytes:
            candidates = sorted(
                (entry for entry in self._entries.values() if not entry.is_pinned),
                key=lambda item: (item.last_accessed_ts, item.sha256),
            )
            for entry in candidates:
                if total <= self.max_bytes:
                    break
                target = self.abs_path_for(entry.cache_rel_path)
                if target.exists():
                    with contextlib.suppress(OSError):
                        os.chmod(target, 0o644)
                    target.unlink(missing_ok=True)
                self._entries.pop(entry.sha256, None)
                total -= entry.size_bytes
                reclaimed += entry.size_bytes
                evicted.append(entry.sha256)

        self._save_index()
        pinned_count = sum(1 for entry in self._entries.values() if entry.is_pinned)
        return EvictionReport(
            evicted_sha256s=evicted,
            reclaimed_bytes=reclaimed,
            remaining_bytes=self.total_bytes(),
            pinned_protected_count=pinned_count,
        )

    def _is_vsec39_reusable(self, entry: CachedAssetEntry) -> bool:
        if not entry.commercial_cleared:
            return False
        try:
            validate_model_license(entry.source_name, entry.license_code)
        except BannedLicenseError:
            return False
        return True

    def find_semantic_match(
        self,
        query_embedding: Sequence[float],
        *,
        asset_kind: str | None = None,
        current_episode_num: int | None = None,
        min_cosine: float = DEFAULT_SEMANTIC_MIN_COSINE,
        cooldown_episodes: int = DEFAULT_COOLDOWN_EPISODES,
        recent_episode_ids: Collection[str] = (),
    ) -> SemanticMatchResult | None:
        """Find highest-cosine cleared asset (`>= 0.86`) outside the 5-episode cooldown."""
        if not query_embedding:
            return None
        if not (0.0 <= min_cosine <= 1.0):
            raise ValueError(f"min_cosine ({min_cosine}) must be in [0.0, 1.0]")
        if cooldown_episodes < 0:
            raise ValueError("cooldown_episodes must be >= 0")

        recent_ids = set(recent_episode_ids)
        best_entry: CachedAssetEntry | None = None
        best_score = -1.0
        best_path: Path | None = None

        for entry in self._entries.values():
            if not self._is_vsec39_reusable(entry):
                continue
            if asset_kind is not None and entry.asset_kind != asset_kind:
                continue
            if entry.embedding is None or len(entry.embedding) != len(query_embedding):
                continue
            if entry.last_used_episode_id and entry.last_used_episode_id in recent_ids:
                continue
            if (
                current_episode_num is not None
                and entry.last_used_episode_num is not None
                and (current_episode_num - entry.last_used_episode_num) < cooldown_episodes
            ):
                continue

            cached_path = self.abs_path_for(entry.cache_rel_path)
            if not cached_path.exists():
                continue

            score = cosine_similarity(query_embedding, entry.embedding)
            if score >= min_cosine and score > best_score:
                best_score = score
                best_entry = entry
                best_path = cached_path

        if best_entry is None or best_path is None:
            return None

        return SemanticMatchResult(
            entry=best_entry,
            cache_path=str(best_path),
            cosine_similarity=round(best_score, 6),
        )
