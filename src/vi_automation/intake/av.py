"""Fail-closed ClamAV Unix-socket zINSTREAM client (VSEC-06, VSEC-36)."""

from __future__ import annotations

import socket
import struct
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Protocol

DEFAULT_CLAMAV_SOCKET = Path("/run/clamav/clamd.sock")
DEFAULT_MAX_DB_AGE_DAYS = 3
_CHUNK_SIZE = 65536


class ClamAVError(RuntimeError):
    """Base error for ClamAV scanning failures."""


class ClamAVUnavailableError(ClamAVError):
    """Raised when clamd is unreachable or fails health ping (fail-closed)."""


class ClamAVStaleDBError(ClamAVError):
    """Raised when ClamAV signature database is missing or older than 3 days (fail-closed)."""


class MalwareDetectedError(ClamAVError):
    """Raised when ClamAV reports a FOUND malware signature."""


@dataclass(frozen=True)
class ClamAVScanResult:
    """Result returned by ClamAVScanner.scan_bytes()."""

    clean: bool
    status: str
    signature: str | None = None
    db_timestamp: datetime | None = None


class ClamAVTransport(Protocol):
    """Injectable transport abstraction for offline unit tests and live Unix sockets."""

    def ping(self) -> bool: ...

    def version_string(self) -> str: ...

    def instream(self, data: bytes) -> str: ...


def parse_clamav_db_timestamp(version_reply: str) -> datetime | None:
    """Parse ClamAV zVERSION reply (`ClamAV 1.4.6/27500/Wed Dec 24 08:15:00 2026`)."""
    parts = [segment.strip() for segment in version_reply.strip("\x00\r\n ").split("/")]
    if len(parts) < 3:
        return None
    date_part = parts[2]
    for fmt in ("%a %b %d %H:%M:%S %Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(date_part, fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


class UnixSocketClamAVTransport:
    """Speaks ClamAV zPING / zVERSION / zINSTREAM strictly over a local Unix socket."""

    def __init__(self, socket_path: Path = DEFAULT_CLAMAV_SOCKET, timeout: float = 10.0) -> None:
        self.socket_path = socket_path
        self.timeout = timeout

    def _connect(self) -> socket.socket:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        sock.connect(str(self.socket_path))
        return sock

    def _recv_all(self, sock: socket.socket) -> str:
        chunks: list[bytes] = []
        while True:
            buf = sock.recv(4096)
            if not buf:
                break
            chunks.append(buf)
            if b"\x00" in buf:
                break
        return b"".join(chunks).decode("utf-8", errors="replace").strip("\x00\r\n ")

    def ping(self) -> bool:
        try:
            with self._connect() as sock:
                sock.sendall(b"zPING\x00")
                return self._recv_all(sock) == "PONG"
        except OSError:
            return False

    def version_string(self) -> str:
        with self._connect() as sock:
            sock.sendall(b"zVERSION\x00")
            return self._recv_all(sock)

    def instream(self, data: bytes) -> str:
        with self._connect() as sock:
            sock.sendall(b"zINSTREAM\x00")
            for offset in range(0, len(data), _CHUNK_SIZE):
                chunk = data[offset : offset + _CHUNK_SIZE]
                sock.sendall(struct.pack("!I", len(chunk)))
                sock.sendall(chunk)
            sock.sendall(struct.pack("!I", 0))
            return self._recv_all(sock)


class ClamAVScanner:
    """Fail-closed AV scanner refusing intake when clamd is down or signatures are >3 days old."""

    def __init__(
        self,
        *,
        transport: ClamAVTransport | None = None,
        socket_path: Path = DEFAULT_CLAMAV_SOCKET,
        max_db_age_days: int = DEFAULT_MAX_DB_AGE_DAYS,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.transport: ClamAVTransport = transport or UnixSocketClamAVTransport(socket_path)
        self.max_db_age_days = max_db_age_days
        self.clock = clock or (lambda: datetime.now(tz=UTC))

    def verify_healthy(self) -> datetime:
        """Fail closed if clamd does not reply PONG or signature DB is older than max age."""
        try:
            ok = self.transport.ping()
        except OSError as exc:
            raise ClamAVUnavailableError(f"ClamAV daemon unreachable: {exc}") from exc
        if not ok:
            raise ClamAVUnavailableError("ClamAV daemon failed zPING health check.")

        try:
            version_reply = self.transport.version_string()
        except OSError as exc:
            raise ClamAVUnavailableError(f"ClamAV zVERSION query failed: {exc}") from exc

        db_ts = parse_clamav_db_timestamp(version_reply)
        if db_ts is None:
            raise ClamAVStaleDBError(
                f"Cannot parse ClamAV signature timestamp from {version_reply!r}; failing closed."
            )

        now = self.clock()
        if now.tzinfo is None:
            now = now.replace(tzinfo=UTC)
        age = now.astimezone(UTC) - db_ts.astimezone(UTC)
        if age > timedelta(days=self.max_db_age_days):
            raise ClamAVStaleDBError(
                f"ClamAV signature DB is {age.days} days old (max {self.max_db_age_days} days); "
                "pausing intake fail-closed."
            )
        return db_ts

    def scan_bytes(self, data: bytes) -> ClamAVScanResult:
        """Scan *data* via zINSTREAM after verifying daemon health and signature freshness."""
        db_ts = self.verify_healthy()

        try:
            reply = self.transport.instream(data)
        except OSError as exc:
            raise ClamAVUnavailableError(f"ClamAV zINSTREAM scan failed: {exc}") from exc

        normalized = reply.strip()
        if normalized.endswith("OK"):
            return ClamAVScanResult(clean=True, status="clean", signature=None, db_timestamp=db_ts)
        if normalized.endswith("FOUND"):
            # Expected format: "stream: Eicar-Signature FOUND"
            body = normalized.removesuffix("FOUND").strip()
            signature = body.split(":", 1)[-1].strip() if ":" in body else body
            return ClamAVScanResult(
                clean=False,
                status=f"infected:{signature}",
                signature=signature,
                db_timestamp=db_ts,
            )
        raise ClamAVUnavailableError(f"Unexpected ClamAV zINSTREAM response: {reply!r}")
