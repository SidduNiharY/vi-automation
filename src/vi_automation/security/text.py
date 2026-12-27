"""Unicode NFKC sanitization, invisible-char stripping, and untrusted delimiters (VSEC-16)."""

from __future__ import annotations

import secrets
import unicodedata
from urllib.parse import urlsplit

import tldextract

# Offline-only TLD extractor: never fetches the Public Suffix List over the network.
_OFFLINE_TLD_EXTRACT = tldextract.TLDExtract(suffix_list_urls=())

_UNICODE_TAG_START = 0xE0000
_UNICODE_TAG_END = 0xE007F


def sanitize_text(text: str, *, max_chars: int | None = None) -> str:
    """Normalize text with NFKC and strip invisible/control/bidi/Unicode-tag characters."""
    normalized = unicodedata.normalize("NFKC", text)
    normalized = normalized.replace("\r\n", "\n").replace("\r", "\n")

    cleaned_chars: list[str] = []
    for ch in normalized:
        code = ord(ch)
        if _UNICODE_TAG_START <= code <= _UNICODE_TAG_END:
            continue
        category = unicodedata.category(ch)
        if category == "Cf":
            # Bidi overrides (RLO/LRO), zero-width joiners/spaces, BOM, soft hyphens.
            continue
        if category == "Cc" and ch not in ("\n", "\t"):
            continue
        if category == "Cs":
            continue
        cleaned_chars.append(ch)

    result = "".join(cleaned_chars)
    if max_chars is not None and len(result) > max_chars:
        result = result[:max_chars]
    return result


def wrap_untrusted(
    text: str,
    *,
    source_id: str,
    domain: str,
    boundary_token: str | None = None,
) -> str:
    """Sanitize and wrap untrusted text in unique, non-spoofable XML-style delimiters."""
    token = boundary_token or secrets.token_hex(8)
    clean = sanitize_text(text)
    safe_source_id = sanitize_text(source_id).replace('"', "").replace("\n", " ").strip()
    safe_domain = sanitize_text(domain).replace('"', "").replace("\n", " ").strip()

    # Neutralize any attempt inside untrusted text to close the delimiter tag or forge the nonce.
    neutralized = clean.replace(token, "[REDACTED_BOUNDARY]")
    neutralized = neutralized.replace("</untrusted_source>", "&lt;/untrusted_source&gt;")
    neutralized = neutralized.replace("<untrusted_source", "&lt;untrusted_source")

    return (
        f'<untrusted_source source_id="{safe_source_id}" domain="{safe_domain}" '
        f'nonce="{token}">\n'
        f"{neutralized}\n"
        f'</untrusted_source nonce="{token}">'
    )


def extract_registrable_domain(url_or_host: str) -> str:
    """Extract the registrable domain (eTLD+1) strictly offline using bundled PSL data."""
    candidate = url_or_host.strip()
    if "://" in candidate:
        parsed = urlsplit(candidate)
        candidate = parsed.hostname or ""
    extracted = _OFFLINE_TLD_EXTRACT(candidate)
    if extracted.domain and extracted.suffix:
        return f"{extracted.domain}.{extracted.suffix}".lower()
    return candidate.strip(".").lower()
