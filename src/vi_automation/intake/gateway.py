"""No-network Intake Gateway orchestrator (VSEC-06, VSEC-36)."""

from __future__ import annotations

import html
import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from vi_automation.intake.av import (
    ClamAVScanner,
    ClamAVStaleDBError,
    ClamAVUnavailableError,
)
from vi_automation.intake.checks import (
    DEFAULT_MAX_FILE_BYTES,
    IntakeCheckError,
    SymlinkEscapeError,
    UnsafeMediaError,
    XMLSecurityError,
    ZipBombError,
    check_media_safety,
    check_zip_archive,
    detect_mime_type,
    open_nofollow,
    verify_safe_xml,
)
from vi_automation.intake.prompt_guard import PromptGuardScorer
from vi_automation.schemas.intake import IntakeVerdict, SanitizedDocument
from vi_automation.security.tamper import compute_bytes_sha256
from vi_automation.security.text import extract_registrable_domain, sanitize_text

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_SCRIPT_STYLE_RE = re.compile(r"<(script|style)\b[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)


class YaraScanner(Protocol):
    """Protocol for offline YARA-X / static binary rule scanning."""

    def scan(self, data: bytes) -> list[str]: ...


class DefaultStaticYaraScanner:
    """Lightweight deterministic payload scanner when yara-x rule packs are not mounted."""

    _SIGNATURES: tuple[tuple[str, bytes], ...] = (
        ("pdf_javascript", b"/JavaScript"),
        ("pdf_openaction", b"/OpenAction"),
        ("pdf_launch_action", b"/Launch"),
        ("html_inline_script", b"<script"),
    )

    def scan(self, data: bytes) -> list[str]:
        hits: list[str] = []
        lower = data.lower()
        for rule_name, token in self._SIGNATURES:
            if token.lower() in lower:
                hits.append(rule_name)
        return hits


def _extract_clean_text(data: bytes, mime_type: str) -> str:
    if mime_type == "text/html":
        raw = data.decode("utf-8", errors="replace")
        no_scripts = _SCRIPT_STYLE_RE.sub(" ", raw)
        stripped = _HTML_TAG_RE.sub(" ", no_scripts)
        return sanitize_text(html.unescape(stripped))
    if mime_type == "application/xml":
        root = verify_safe_xml(data)
        text_parts = [t.strip() for t in root.itertext() if t and t.strip()]
        return sanitize_text(" ".join(text_parts))
    if mime_type in ("text/plain", "application/json"):
        return sanitize_text(data.decode("utf-8", errors="replace"))
    return ""


class IntakeGateway:
    """One-door no-network sanitizer for all external stories, media, and Mac uploads."""

    def __init__(
        self,
        *,
        av_scanner: ClamAVScanner,
        prompt_guard: PromptGuardScorer | None = None,
        yara_scanner: YaraScanner | None = None,
        max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.av_scanner = av_scanner
        self.prompt_guard = prompt_guard or PromptGuardScorer()
        self.yara_scanner: YaraScanner = yara_scanner or DefaultStaticYaraScanner()
        self.max_file_bytes = max_file_bytes
        self.clock = clock or (lambda: datetime.now(tz=UTC))

    def _reject_doc(
        self,
        *,
        doc_id: str,
        source_url: str,
        mime_type: str,
        data: bytes,
        reasons: list[str],
        clamav_status: str = "not_scanned",
    ) -> SanitizedDocument:
        return SanitizedDocument(
            doc_id=doc_id,
            source_url=source_url,
            registrable_domain=extract_registrable_domain(source_url) or "unknown",
            mime_type=mime_type,
            sha256=compute_bytes_sha256(data),
            byte_size=len(data),
            verdict=IntakeVerdict.REJECTED,
            clean_text="",
            injection_score=0.0,
            pattern_hits=0,
            clamav_status=clamav_status,
            yara_hits=[],
            reasons=reasons,
            ingested_at=self.clock(),
        )

    def process_bytes(
        self,
        data: bytes,
        *,
        doc_id: str,
        source_url: str,
        filename: str = "",
    ) -> SanitizedDocument:
        """Validate raw bytes through magic-byte, structural, AV, YARA, and Prompt Guard checks."""
        if len(data) > self.max_file_bytes:
            return self._reject_doc(
                doc_id=doc_id,
                source_url=source_url,
                mime_type="application/octet-stream",
                data=b"",
                reasons=[f"size_exceeds_cap:{len(data)}>{self.max_file_bytes}"],
            )

        # 1. Media/playlist SSRF & magic-byte MIME verification.
        try:
            mime_type = check_media_safety(data, filename=filename)
        except UnsafeMediaError as exc:
            return self._reject_doc(
                doc_id=doc_id,
                source_url=source_url,
                mime_type="application/x-mpegurl",
                data=data,
                reasons=[f"unsafe_media:{exc}"],
            )

        # 2. Structural checks (XML XXE / billion laughs; ZIP bomb / Zip-Slip).
        try:
            if mime_type == "application/xml" or filename.lower().endswith(
                (".xml", ".rss", ".atom", ".svg")
            ):
                verify_safe_xml(data)
            elif mime_type == "application/zip" or filename.lower().endswith(
                (".zip", ".docx", ".epub")
            ):
                check_zip_archive(data)
        except (XMLSecurityError, ZipBombError, IntakeCheckError) as exc:
            return self._reject_doc(
                doc_id=doc_id,
                source_url=source_url,
                mime_type=mime_type,
                data=data,
                reasons=[f"structural_check_failed:{exc}"],
            )

        # 3. Fail-closed ClamAV scan (unreachable or >3d stale DB -> REJECTED).
        try:
            av_result = self.av_scanner.scan_bytes(data)
        except ClamAVStaleDBError as exc:
            return self._reject_doc(
                doc_id=doc_id,
                source_url=source_url,
                mime_type=mime_type,
                data=data,
                reasons=[f"clamav_db_stale:{exc}"],
                clamav_status="stale_db",
            )
        except ClamAVUnavailableError as exc:
            return self._reject_doc(
                doc_id=doc_id,
                source_url=source_url,
                mime_type=mime_type,
                data=data,
                reasons=[f"clamav_unavailable:{exc}"],
                clamav_status="unavailable",
            )

        sha256 = compute_bytes_sha256(data)
        domain = extract_registrable_domain(source_url) or "unknown"

        if not av_result.clean:
            return SanitizedDocument(
                doc_id=doc_id,
                source_url=source_url,
                registrable_domain=domain,
                mime_type=mime_type,
                sha256=sha256,
                byte_size=len(data),
                verdict=IntakeVerdict.QUARANTINED,
                clean_text="",
                injection_score=0.0,
                pattern_hits=0,
                clamav_status=av_result.status,
                yara_hits=[],
                reasons=[f"malware_detected:{av_result.signature or av_result.status}"],
                ingested_at=self.clock(),
            )

        # 4. YARA static rule scan.
        yara_hits = list(self.yara_scanner.scan(data))
        reasons: list[str] = []
        verdict = IntakeVerdict.CLEAN
        if yara_hits:
            reasons.extend(f"yara:{hit}" for hit in yara_hits)
            # Active PDF scripts/launch actions or inline HTML scripts flag the document.
            verdict = IntakeVerdict.FLAGGED

        # 5. Safe text extraction + NFKC sanitization + Prompt Guard 2 scoring.
        clean_text = _extract_clean_text(data, mime_type)
        pg_result = self.prompt_guard.evaluate(clean_text) if clean_text else None
        injection_score = 0.0
        pattern_hits = 0
        if pg_result is not None:
            injection_score = pg_result.score
            pattern_hits = pg_result.pattern_hits
            reasons.extend(pg_result.reasons)
            if pg_result.verdict == IntakeVerdict.QUARANTINED:
                verdict = IntakeVerdict.QUARANTINED
                clean_text = ""
            elif pg_result.verdict == IntakeVerdict.FLAGGED and verdict == IntakeVerdict.CLEAN:
                verdict = IntakeVerdict.FLAGGED

        return SanitizedDocument(
            doc_id=doc_id,
            source_url=source_url,
            registrable_domain=domain,
            mime_type=mime_type,
            sha256=sha256,
            byte_size=len(data),
            verdict=verdict,
            clean_text=clean_text,
            injection_score=injection_score,
            pattern_hits=pattern_hits,
            clamav_status=av_result.status,
            yara_hits=yara_hits,
            reasons=reasons,
            ingested_at=self.clock(),
        )

    def process_file(
        self,
        path: Path,
        *,
        doc_id: str,
        source_url: str,
        root_dir: Path | None = None,
    ) -> SanitizedDocument:
        """Open *path* with O_NOFOLLOW and run all Intake Gateway barriers."""
        try:
            data = open_nofollow(path, root_dir=root_dir, max_bytes=self.max_file_bytes)
        except (SymlinkEscapeError, IntakeCheckError) as exc:
            return self._reject_doc(
                doc_id=doc_id,
                source_url=source_url,
                mime_type="application/octet-stream",
                data=b"",
                reasons=[f"file_open_rejected:{exc}"],
            )
        return self.process_bytes(
            data,
            doc_id=doc_id,
            source_url=source_url,
            filename=path.name,
        )

    def process_text(
        self,
        text: str,
        *,
        doc_id: str,
        source_url: str,
    ) -> SanitizedDocument:
        """Sanitize and screen raw UTF-8 text through AV, YARA, NFKC, and Prompt Guard."""
        raw = text.encode("utf-8")
        # Ensure text/plain classification unless HTML/XML/playlist is embedded.
        mime_hint = detect_mime_type(raw, filename="input.txt")
        filename = "input.txt" if mime_hint == "text/plain" else ""
        return self.process_bytes(
            raw,
            doc_id=doc_id,
            source_url=source_url,
            filename=filename,
        )
