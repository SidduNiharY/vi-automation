"""Structural, magic-byte, XML, archive, and ffprobe safety checks (VSEC-06, VSEC-36)."""

from __future__ import annotations

import io
import os
import stat
import zipfile
from pathlib import Path
from xml.etree.ElementTree import Element

from defusedxml import DefusedXmlException
from defusedxml import ElementTree as DefusedET

DEFAULT_MAX_FILE_BYTES = 50 * 1024 * 1024  # 50 MiB
DEFAULT_ZIP_MAX_ENTRIES = 500
DEFAULT_ZIP_MAX_UNCOMPRESSED_BYTES = 200 * 1024 * 1024  # 200 MiB
DEFAULT_ZIP_MAX_RATIO = 100.0

ALLOWED_MEDIA_FORMATS: tuple[str, ...] = (
    "mov",
    "mp4",
    "matroska",
    "webm",
    "png_pipe",
    "jpeg_pipe",
    "webp_pipe",
    "wav",
    "mp3",
    "flac",
    "ogg",
)

FORBIDDEN_PLAYLIST_EXTENSIONS: frozenset[str] = frozenset(
    {".m3u", ".m3u8", ".pls", ".asx", ".xspf", ".concat", ".ffconcat"}
)

FORBIDDEN_PLAYLIST_MARKERS: tuple[bytes, ...] = (
    b"#EXTM3U",
    b"#EXT-X-",
    b"ffconcat version",
)


class IntakeCheckError(ValueError):
    """Base error raised when an untrusted file fails structural safety checks."""


class SymlinkEscapeError(IntakeCheckError):
    """Raised when a file or parent path contains a symlink or escapes its root."""


class InvalidMimeError(IntakeCheckError):
    """Raised when file bytes do not match an allowed or recognizable MIME type."""


class XMLSecurityError(IntakeCheckError):
    """Raised when XML/RSS/Atom/SVG input triggers XXE, DTD, or entity-expansion traps."""


class ZipBombError(IntakeCheckError):
    """Raised when a ZIP archive fails ratio, size, traversal, symlink, or encryption checks."""


class UnsafeMediaError(IntakeCheckError):
    """Raised when media input contains playlist SSRF markers or disallowed container formats."""


def open_nofollow(
    path: Path,
    *,
    root_dir: Path | None = None,
    max_bytes: int = DEFAULT_MAX_FILE_BYTES,
) -> bytes:
    """Safely read *path* without following symlinks and enforcing *max_bytes* before reading."""
    if path.is_symlink():
        raise SymlinkEscapeError(f"Refusing to open symlink: {path}")

    if root_dir is not None:
        resolved_root = root_dir.resolve()
        # Check every parent component inside root_dir for symlink traversal.
        try:
            rel = path.relative_to(root_dir)
        except ValueError as exc:
            raise SymlinkEscapeError(f"Path {path} is outside root {root_dir}.") from exc
        cursor = root_dir
        for part in rel.parts:
            if part in ("", ".", ".."):
                raise SymlinkEscapeError(f"Forbidden path segment {part!r} in {path}.")
            cursor = cursor / part
            if cursor.is_symlink():
                raise SymlinkEscapeError(f"Symlink component detected at {cursor}.")
        if not path.resolve().is_relative_to(resolved_root):
            raise SymlinkEscapeError(f"Resolved path escapes root {root_dir}: {path}")

    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW

    try:
        fd = os.open(path, flags)
    except OSError as exc:
        raise SymlinkEscapeError(f"O_NOFOLLOW open failed for {path}: {exc}") from exc

    with os.fdopen(fd, "rb") as handle:
        st = os.fstat(handle.fileno())
        if not stat.S_ISREG(st.st_mode):
            raise IntakeCheckError(f"Refusing non-regular file: {path}")
        if st.st_size > max_bytes:
            raise IntakeCheckError(
                f"File {path.name} size {st.st_size} exceeds cap {max_bytes} bytes."
            )
        data = handle.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise IntakeCheckError(f"File {path.name} exceeded cap {max_bytes} bytes during read.")
        return data


def _sniff_magic_bytes(data: bytes, filename: str = "") -> str:
    """Deterministic pure-Python magic-byte sniffer (fallback when libmagic is absent)."""
    head = data[:512]
    stripped = head.lstrip()
    upper_head = stripped.upper()

    for marker in FORBIDDEN_PLAYLIST_MARKERS:
        if marker.upper() in upper_head:
            return "application/x-mpegurl"

    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"RIFF") and len(head) >= 12:
        fourcc = head[8:12]
        if fourcc == b"WEBP":
            return "image/webp"
        if fourcc == b"WAVE":
            return "audio/wav"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if head.startswith(b"%PDF-"):
        return "application/pdf"
    if head.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")):
        return "application/zip"
    if len(head) >= 12 and head[4:8] == b"ftyp":
        return "video/mp4"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "video/webm"
    if head.startswith(b"fLaC"):
        return "audio/flac"
    if head.startswith(b"OggS"):
        return "audio/ogg"
    if head.startswith(b"ID3") or (len(head) >= 2 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0):
        return "audio/mpeg"

    lower_stripped = stripped.lower()
    if lower_stripped.startswith((b"<?xml", b"<rss", b"<feed", b"<svg", b"<!doctype xml")):
        return "application/xml"
    if lower_stripped.startswith((b"<!doctype html", b"<html")):
        return "text/html"
    if lower_stripped.startswith((b"{", b"[")) and filename.lower().endswith(".json"):
        return "application/json"

    try:
        data[:4096].decode("utf-8")
    except UnicodeDecodeError:
        return "application/octet-stream"
    return "text/plain"


def detect_mime_type(data: bytes, filename: str = "") -> str:
    """Detect true MIME type using magic bytes (libmagic if available + deterministic checks)."""
    # Always inspect playlist SSRF markers first regardless of libmagic version.
    sniffed = _sniff_magic_bytes(data, filename=filename)
    if sniffed == "application/x-mpegurl":
        return sniffed

    try:
        import magic  # type: ignore[import-not-found]
    except ImportError:
        return sniffed

    try:
        detected = str(magic.from_buffer(data[:4096], mime=True)).strip().lower()
    except Exception:
        return sniffed
    if not detected or detected == "application/octet-stream":
        return sniffed
    return detected


def verify_safe_xml(data: bytes) -> Element:
    """Parse XML/RSS/Atom/SVG strictly via defusedxml with DTD & external entities forbidden."""
    try:
        return DefusedET.fromstring(
            data,
            forbid_dtd=True,
            forbid_entities=True,
            forbid_external=True,
        )
    except DefusedXmlException as exc:
        raise XMLSecurityError(f"Blocked unsafe XML/XXE/entity payload: {exc}") from exc
    except Exception as exc:
        raise XMLSecurityError(f"Malformed XML payload: {exc}") from exc


def check_zip_archive(
    data: bytes,
    *,
    max_entries: int = DEFAULT_ZIP_MAX_ENTRIES,
    max_uncompressed_bytes: int = DEFAULT_ZIP_MAX_UNCOMPRESSED_BYTES,
    max_compression_ratio: float = DEFAULT_ZIP_MAX_RATIO,
) -> dict[str, int]:
    """Validate ZIP bytes against zip bombs, Zip-Slip traversal, symlinks, and encryption."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise ZipBombError(f"Corrupt or invalid ZIP archive: {exc}") from exc

    with archive:
        infos = archive.infolist()
        if len(infos) > max_entries:
            raise ZipBombError(
                f"Archive contains {len(infos)} entries, exceeding cap {max_entries}."
            )

        total_uncompressed = 0
        total_compressed = max(len(data), 1)

        for info in infos:
            # 1. Encrypted archive entries cannot be inspected.
            if info.flag_bits & 0x1:
                raise ZipBombError(f"Encrypted ZIP entry is forbidden: {info.filename!r}")

            # 2. Zip-Slip traversal checks.
            norm_name = info.filename.replace("\\", "/")
            if (
                norm_name.startswith("/")
                or norm_name.startswith("..")
                or "/../" in norm_name
                or norm_name.endswith("/..")
                or ":" in norm_name.split("/", 1)[0]
            ):
                raise ZipBombError(f"Path traversal detected in ZIP entry: {info.filename!r}")

            # 3. Symlink entry check (Unix mode bits in upper 16 bits of external_attr).
            unix_mode = info.external_attr >> 16
            if stat.S_ISLNK(unix_mode):
                raise ZipBombError(f"Symlink entry forbidden in ZIP archive: {info.filename!r}")

            # 4. Stream actual decompressed bytes instead of trusting forged headers.
            entry_inflated = 0
            with archive.open(info, "r") as member:
                while True:
                    chunk = member.read(65536)
                    if not chunk:
                        break
                    entry_inflated += len(chunk)
                    total_uncompressed += len(chunk)
                    if total_uncompressed > max_uncompressed_bytes:
                        raise ZipBombError(
                            f"Archive inflated size exceeded cap ({max_uncompressed_bytes} bytes)."
                        )

            entry_compressed = max(info.compress_size, 1)
            if entry_inflated > 0 and (entry_inflated / entry_compressed) > max_compression_ratio:
                raise ZipBombError(
                    f"Zip bomb ratio detected on {info.filename!r} "
                    f"({entry_inflated / entry_compressed:.1f}:1 > {max_compression_ratio}:1)."
                )

        overall_ratio = total_uncompressed / total_compressed
        if overall_ratio > max_compression_ratio:
            raise ZipBombError(
                f"Overall archive compression ratio {overall_ratio:.1f}:1 exceeds "
                f"{max_compression_ratio}:1."
            )

        return {
            "entries": len(infos),
            "uncompressed_bytes": total_uncompressed,
            "compressed_bytes": len(data),
        }


def _find_forbidden_playlist_suffix(filename: str) -> str | None:
    if not filename:
        return None
    for suffix in Path(filename).suffixes:
        lowered = suffix.lower()
        if lowered in FORBIDDEN_PLAYLIST_EXTENSIONS:
            return lowered
    return None


def check_media_safety(data: bytes, filename: str = "") -> str:
    """Reject HLS/M3U8/ffconcat playlist SSRF payloads and validate media magic bytes."""
    bad_suffix = _find_forbidden_playlist_suffix(filename)
    if bad_suffix is not None:
        raise UnsafeMediaError(f"Forbidden media playlist extension: {bad_suffix!r}")

    upper_head = data[:512].lstrip().upper()
    for marker in FORBIDDEN_PLAYLIST_MARKERS:
        if marker.upper() in upper_head:
            raise UnsafeMediaError(f"Forbidden playlist directive detected ({marker.decode()}).")

    mime = detect_mime_type(data, filename=filename)
    if mime == "application/x-mpegurl":
        raise UnsafeMediaError("Blocked HLS/M3U8 playlist payload.")
    return mime


def build_ffprobe_command(file_path: Path, *, ffprobe_bin: str = "ffprobe") -> list[str]:
    """Build a hardened ffprobe argv enforcing -protocol_whitelist file & format whitelist."""
    bad_suffix = _find_forbidden_playlist_suffix(file_path.name)
    if bad_suffix is not None:
        raise UnsafeMediaError(f"Refusing to run ffprobe on playlist extension {bad_suffix!r}.")
    if str(file_path).startswith("-"):
        raise UnsafeMediaError("Refusing filename starting with '-' to prevent option injection.")

    return [
        ffprobe_bin,
        "-v",
        "error",
        "-protocol_whitelist",
        "file",
        "-format_whitelist",
        ",".join(ALLOWED_MEDIA_FORMATS),
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(file_path),
    ]
