"""Streaming SHA-256 hashing and Publisher Outbox tamper-seal verification (VSEC-38)."""

from __future__ import annotations

import hashlib
import hmac
import os
from pathlib import Path

_DEFAULT_CHUNK_SIZE = 65536


class TamperMismatchError(RuntimeError):
    """Raised when an artifact's SHA-256 digest does not match its signed seal."""


def compute_bytes_sha256(data: bytes) -> str:
    """Return lowercase 64-char hex SHA-256 digest of *data*."""
    return hashlib.sha256(data).hexdigest()


def compute_file_sha256(
    path: Path,
    *,
    chunk_size: int = _DEFAULT_CHUNK_SIZE,
    follow_symlinks: bool = False,
) -> str:
    """Compute SHA-256 of *path* in chunks; refuses symlinks by default via O_NOFOLLOW."""
    flags = os.O_RDONLY
    if not follow_symlinks and hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW

    try:
        fd = os.open(path, flags)
    except OSError as exc:
        raise TamperMismatchError(f"Cannot safely open artifact {path}: {exc}") from exc

    digest = hashlib.sha256()
    with os.fdopen(fd, "rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def verify_file_sha256(
    path: Path,
    expected_sha256: str,
    *,
    follow_symlinks: bool = False,
) -> str:
    """Verify *path* matches *expected_sha256* using constant-time comparison."""
    expected = expected_sha256.strip().lower()
    if len(expected) != 64:
        raise TamperMismatchError("Expected SHA-256 digest must be 64 hex characters.")

    actual = compute_file_sha256(path, follow_symlinks=follow_symlinks)
    if not hmac.compare_digest(actual, expected):
        raise TamperMismatchError(
            f"Artifact SHA-256 mismatch for {path.name}: expected {expected[:12]}..., "
            f"actual {actual[:12]}..."
        )
    return actual


def verify_publish_seal(
    artifact_path: Path,
    *,
    expected_artifact_sha256: str,
    ticket_artifact_sha256: str,
) -> str:
    """Double-verify ticket seal against outbox hash and live MP4 bytes on disk (VSEC-38)."""
    expected = expected_artifact_sha256.strip().lower()
    ticket = ticket_artifact_sha256.strip().lower()
    if len(expected) != 64 or len(ticket) != 64:
        raise TamperMismatchError("Artifact and ticket SHA-256 digests must be 64 hex chars.")
    if not hmac.compare_digest(expected, ticket):
        raise TamperMismatchError(
            "Outbox artifact SHA-256 does not match owner confirmation ticket seal."
        )
    return verify_file_sha256(artifact_path, expected, follow_symlinks=False)
