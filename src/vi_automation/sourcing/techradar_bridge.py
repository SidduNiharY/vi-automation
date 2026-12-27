"""Strictly read-only TechRadarBrain vault bridge (filesystem mirror & FastMCP abstraction).

Enforces SEC-24 / VD6 parity:
- Symlink & path-traversal blocking at every directory segment.
- `.md` files ONLY, strictly <= 200 KB (`MAX_NOTE_BYTES`).
- Maximum 10 search results (`MAX_SEARCH_RESULTS`).
- HARD EXCLUSION of `Clippings/` (case-insensitive) so untrusted clippings never enter facts.
"""

from __future__ import annotations

import os
from pathlib import Path, PurePosixPath
from typing import Any, Protocol, runtime_checkable

import yaml
from pydantic import BaseModel, ConfigDict, Field

MAX_NOTE_BYTES = 200_000
MAX_SEARCH_RESULTS = 10
EXCLUDED_SEGMENTS: frozenset[str] = frozenset({"clippings", ".obsidian", ".git", ".trash"})


class UntrustedVaultPathError(ValueError):
    """Raised when a vault path violates traversal, symlink, extension, size, or Clippings rules."""


class VaultSearchHit(BaseModel):
    """Search result returned by TechRadarBrain read-only vault bridge."""

    model_config = ConfigDict(extra="forbid")

    relative_path: str = Field(min_length=1)
    title: str = Field(min_length=1)
    snippet: str = ""
    rank: int = Field(ge=0)


class VaultNote(BaseModel):
    """Read-only verified note payload from TechRadarBrain."""

    model_config = ConfigDict(extra="forbid")

    relative_path: str = Field(min_length=1)
    title: str = Field(min_length=1)
    frontmatter: dict[str, Any] = Field(default_factory=dict)
    body: str = ""
    byte_size: int = Field(ge=0, le=MAX_NOTE_BYTES)


@runtime_checkable
class VaultMCPClient(Protocol):
    """Minimal read-only FastMCP client interface matching TechRadarBrain SEC-24."""

    async def search_notes(
        self, query: str, limit: int = MAX_SEARCH_RESULTS
    ) -> list[dict[str, Any]]: ...

    async def read_note(self, path: str) -> str: ...


def validate_vault_relative_path(rel_path: str) -> PurePosixPath:
    """Validate relative vault path against traversal, Clippings/ exclusion, and .md suffix."""
    if not rel_path or not rel_path.strip():
        raise UntrustedVaultPathError("Vault path cannot be empty")
    if "\x00" in rel_path:
        raise UntrustedVaultPathError("Vault path cannot contain NUL bytes")
    if rel_path.startswith(("/", "\\")) or ":" in rel_path.split("/")[0]:
        raise UntrustedVaultPathError(
            f"Absolute or drive-qualified vault path refused: {rel_path!r}"
        )

    normalized = rel_path.replace("\\", "/")
    posix = PurePosixPath(normalized)
    if posix.is_absolute():
        raise UntrustedVaultPathError(f"Absolute vault path refused: {rel_path!r}")

    for part in posix.parts:
        if part in {"..", "."}:
            raise UntrustedVaultPathError(f"Path traversal segment refused: {rel_path!r}")
        if part.lower() in EXCLUDED_SEGMENTS:
            raise UntrustedVaultPathError(
                f"Excluded untrusted vault directory {part!r} blocked: {rel_path!r}"
            )

    if posix.suffix.lower() != ".md":
        raise UntrustedVaultPathError(f"Only .md vault notes are permitted: {rel_path!r}")

    return posix


def _parse_frontmatter(raw_text: str, fallback_title: str) -> tuple[str, dict[str, Any], str]:
    frontmatter: dict[str, Any] = {}
    body = raw_text
    if raw_text.startswith("---\n"):
        end_idx = raw_text.find("\n---\n", 4)
        if end_idx != -1:
            yaml_block = raw_text[4:end_idx]
            parsed = yaml.safe_load(yaml_block)
            if isinstance(parsed, dict):
                frontmatter = parsed
            body = raw_text[end_idx + 5 :]

    title = str(frontmatter.get("title") or "").strip()
    if not title:
        for line in body.splitlines():
            stripped = line.strip()
            if stripped.startswith("# "):
                title = stripped[2:].strip()
                break
    return title or fallback_title, frontmatter, body


class FilesystemVaultReader:
    """Strictly read-only TechRadarBrain Syncthing receive-only mirror reader."""

    def __init__(self, vault_root: Path) -> None:
        self.vault_root = vault_root

    def _resolve_safe_path(self, rel_path: str) -> Path:
        posix = validate_vault_relative_path(rel_path)
        root_resolved = self.vault_root.resolve()
        if self.vault_root.is_symlink():
            raise UntrustedVaultPathError("Vault root itself cannot be a symlink")

        current = self.vault_root
        for part in posix.parts:
            current = current / part
            if current.is_symlink():
                raise UntrustedVaultPathError(
                    f"Symlink blocked at segment {part!r} in {rel_path!r}"
                )

        resolved = current.resolve()
        if not resolved.is_relative_to(root_resolved):
            raise UntrustedVaultPathError(f"Resolved path escapes vault root: {rel_path!r}")
        return current

    def read_note(self, rel_path: str) -> VaultNote:
        """Read one verified .md note (<= 200 KB), refusing symlinks and Clippings/."""
        target = self._resolve_safe_path(rel_path)
        if not target.exists() or not target.is_file():
            raise FileNotFoundError(f"Vault note not found: {rel_path!r}")

        # Open with O_NOFOLLOW when available to prevent TOCTOU symlink swap.
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(target, flags)
        try:
            stat = os.fstat(fd)
            if stat.st_size > MAX_NOTE_BYTES:
                raise UntrustedVaultPathError(
                    f"Vault note {rel_path!r} size {stat.st_size} exceeds {MAX_NOTE_BYTES} bytes"
                )
            raw_bytes = os.read(fd, MAX_NOTE_BYTES + 1)
        finally:
            os.close(fd)

        if len(raw_bytes) > MAX_NOTE_BYTES:
            raise UntrustedVaultPathError(
                f"Vault note {rel_path!r} exceeded {MAX_NOTE_BYTES} bytes while reading"
            )

        text = raw_bytes.decode("utf-8", errors="replace")
        title, frontmatter, body = _parse_frontmatter(text, fallback_title=target.stem)
        return VaultNote(
            relative_path=validate_vault_relative_path(rel_path).as_posix(),
            title=title,
            frontmatter=frontmatter,
            body=body,
            byte_size=len(raw_bytes),
        )

    def search_notes(self, query: str, limit: int = MAX_SEARCH_RESULTS) -> list[VaultSearchHit]:
        """Search verified .md notes (max 10 results), hard-excluding Clippings/ and symlinks."""
        capped_limit = max(1, min(limit, MAX_SEARCH_RESULTS))
        needle = query.strip().lower()
        if not needle or not self.vault_root.exists():
            return []

        hits: list[VaultSearchHit] = []
        for dirpath, dirnames, filenames in os.walk(self.vault_root, followlinks=False):
            current_dir = Path(dirpath)
            # Prune excluded directories and symlink directories in-place.
            dirnames[:] = [
                d
                for d in sorted(dirnames)
                if d.lower() not in EXCLUDED_SEGMENTS and not (current_dir / d).is_symlink()
            ]
            for filename in sorted(filenames):
                if not filename.lower().endswith(".md"):
                    continue
                full_path = current_dir / filename
                if full_path.is_symlink():
                    continue
                rel = full_path.relative_to(self.vault_root).as_posix()
                try:
                    note = self.read_note(rel)
                except (UntrustedVaultPathError, OSError):
                    continue

                title_l = note.title.lower()
                fname_l = filename.lower()
                fm_l = str(note.frontmatter).lower()
                body_l = note.body.lower()

                rank: int | None = None
                if needle in title_l:
                    rank = 0
                elif needle in fname_l:
                    rank = 1
                elif needle in fm_l:
                    rank = 2
                elif needle in body_l:
                    rank = 3

                if rank is not None:
                    snippet = note.body.strip().replace("\n", " ")[:200]
                    hits.append(
                        VaultSearchHit(
                            relative_path=note.relative_path,
                            title=note.title,
                            snippet=snippet,
                            rank=rank,
                        )
                    )

        hits.sort(key=lambda h: (h.rank, h.relative_path))
        return hits[:capped_limit]


class FastMCPVaultBridge:
    """Guarded async wrapper over TechRadarBrain's read-only FastMCP client."""

    def __init__(self, client: VaultMCPClient) -> None:
        self._client = client

    async def search_notes(
        self, query: str, limit: int = MAX_SEARCH_RESULTS
    ) -> list[VaultSearchHit]:
        capped_limit = max(1, min(limit, MAX_SEARCH_RESULTS))
        raw_hits = await self._client.search_notes(query=query, limit=capped_limit)
        safe_hits: list[VaultSearchHit] = []
        for idx, item in enumerate(raw_hits):
            rel_path = str(item.get("path") or item.get("relative_path") or "")
            try:
                validated = validate_vault_relative_path(rel_path)
            except UntrustedVaultPathError:
                continue
            safe_hits.append(
                VaultSearchHit(
                    relative_path=validated.as_posix(),
                    title=str(item.get("title") or validated.stem),
                    snippet=str(item.get("snippet") or "")[:200],
                    rank=int(item.get("rank", idx)),
                )
            )
            if len(safe_hits) >= capped_limit:
                break
        return safe_hits

    async def read_note(self, rel_path: str) -> VaultNote:
        validated = validate_vault_relative_path(rel_path)
        raw_text = await self._client.read_note(validated.as_posix())
        encoded = raw_text.encode("utf-8")
        if len(encoded) > MAX_NOTE_BYTES:
            raise UntrustedVaultPathError(
                f"MCP vault note {rel_path!r} size {len(encoded)} exceeds {MAX_NOTE_BYTES} bytes"
            )
        title, frontmatter, body = _parse_frontmatter(raw_text, fallback_title=validated.stem)
        return VaultNote(
            relative_path=validated.as_posix(),
            title=title,
            frontmatter=frontmatter,
            body=body,
            byte_size=len(encoded),
        )
