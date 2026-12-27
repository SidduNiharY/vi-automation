"""Profile 1, Profile 2, Trends, and Archival Media async sourcing connectors."""

from __future__ import annotations

import csv
import hashlib
import html
import io
import re
from collections.abc import Set as AbstractSet
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import defusedxml.ElementTree as DefusedET
import httpx
from pydantic import BaseModel, ConfigDict, Field

from vi_automation.compliance.licenses import (
    BannedLicenseError,
    validate_asset_provenance,
    validate_source_name,
)
from vi_automation.schemas.story_spec import AssetProvenance
from vi_automation.security.ssrf import (
    DEFAULT_TEXT_MAX_BYTES,
    PinnedSSRFClient,
    ResolverFn,
    load_domain_allowlist,
)
from vi_automation.settings import get_settings
from vi_automation.sourcing.rate_limiter import (
    YOUTUBE_CACHE_TTL_SECONDS,
    CacheTTLError,
    TokenBucketRateLimiter,
    is_cache_entry_fresh,
)

WIKIMEDIA_DEFAULT_USER_AGENT = (
    "VIAutomationStoryEngine/1.0 (https://github.com/vi-automation; contact@vi-automation.local)"
)

BANNED_SHORTENER_HOSTS: frozenset[str] = frozenset({"bit.ly", "t.co", "tinyurl.com"})

DEFAULT_SOURCING_ALLOWLIST: frozenset[str] = frozenset(
    {
        # Profile 1 — Tech & AI
        "hacker-news.firebaseio.com",
        "api.github.com",
        "github.com",
        "export.arxiv.org",
        "arxiv.org",
        "api.openalex.org",
        "api.crossref.org",
        "huggingface.co",
        "blog.cloudflare.com",
        "openai.com",
        "deepmind.google",
        "www.anthropic.com",
        "engineering.fb.com",
        "stripe.com",
        # Profile 2 — History, Psychology & Data
        "en.wikipedia.org",
        "api.wikimedia.org",
        "eutils.ncbi.nlm.nih.gov",
        "pmc.ncbi.nlm.nih.gov",
        "www.loc.gov",
        "tile.loc.gov",
        "api.si.edu",
        "ids.si.edu",
        "api.worldbank.org",
        "ourworldindata.org",
        # Trends & Audience Signal
        "trends.google.com",
        "www.googleapis.com",
        # Archival Media (allow_media.txt)
        "images-api.nasa.gov",
        "images-assets.nasa.gov",
        "commons.wikimedia.org",
        "upload.wikimedia.org",
        "api.openverse.org",
        "api.pexels.com",
        "images.pexels.com",
        "videos.pexels.com",
        "freesound.org",
        "cdn.freesound.org",
    }
)

_ATOM_NS = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}

_HTML_TAG_RE = re.compile(r"<[^>]+>")

_NASA_FLAG_RE = re.compile(
    r"\b(nasa\s+logo|meatball|worm\s+logo|nasa\s+seal|insignia|astronaut|crew\s+portrait|"
    r"esa|jaxa|spacex|boeing|©|copyright)\b",
    re.IGNORECASE,
)

_WIKIMEDIA_FORBIDDEN_LICENSE_RE = re.compile(
    r"\b(?:by-sa|cc-by-sa|sa|share-?alike|gfdl|by-nc|cc-by-nc|non-?commercial|nc|"
    r"by-nd|cc-by-nd|nd|fair\s*use|copyright)\b",
    re.IGNORECASE,
)

# Ordered longest-prefix-first for matching Wikimedia Commons LicenseShortName variants
# (e.g. "Public domain NASA" -> PD, "CC BY 4.0 (ESA)" -> CC-BY-4.0).
_WIKIMEDIA_ALLOWED_LICENSE_PREFIXES: tuple[tuple[str, str, bool], ...] = (
    ("public domain", "PD", False),
    ("cc0 1.0", "CC0-1.0", False),
    ("cc0", "CC0", False),
    ("pdm", "PDM", False),
    ("pd", "PD", False),
    ("cc by 4.0", "CC-BY-4.0", True),
    ("cc-by-4.0", "CC-BY-4.0", True),
    ("cc by 3.0", "CC-BY-3.0", True),
    ("cc-by-3.0", "CC-BY-3.0", True),
    ("cc by 2.0", "CC-BY", True),
    ("cc-by-2.0", "CC-BY", True),
    ("cc by", "CC-BY", True),
    ("cc-by", "CC-BY", True),
)


def _load_default_allowlist() -> frozenset[str]:
    """Load Squid allow_stories.txt + allow_media.txt when available, else built-in defaults."""
    repo_root = Path(__file__).resolve().parents[3]
    squid_dir = repo_root / "infra" / "squid"
    domains: set[str] = set()
    for fname in ("allow_stories.txt", "allow_media.txt"):
        candidate = squid_dir / fname
        if candidate.is_file():
            domains.update(load_domain_allowlist(candidate))
    return frozenset(domains) if domains else DEFAULT_SOURCING_ALLOWLIST


def _strip_html_text(value: str) -> str:
    """Strip HTML markup and collapse whitespace from metadata fields like Wikimedia Artist."""
    plain = html.unescape(_HTML_TAG_RE.sub(" ", value))
    return " ".join(plain.split()).strip()


def _resolve_wikimedia_license(raw_license: str) -> tuple[str, bool] | None:
    """Classify Wikimedia LicenseShortName strictly into (license_code, attribution_required)."""
    norm_lic = " ".join(raw_license.strip().lower().split())
    if not norm_lic:
        return None
    if _WIKIMEDIA_FORBIDDEN_LICENSE_RE.search(norm_lic):
        return None
    for prefix, code, attr_required in _WIKIMEDIA_ALLOWED_LICENSE_PREFIXES:
        if (
            norm_lic == prefix
            or norm_lic.startswith(f"{prefix} ")
            or norm_lic.startswith(f"{prefix}-")
            or norm_lic.startswith(f"{prefix}(")
        ):
            return code, attr_required
    return None


def ensure_source_allowed(source_or_url: str) -> None:
    """Enforce VSEC-39 banned-source rules on source names and target URLs."""
    validate_source_name(source_or_url)
    lowered = source_or_url.strip().lower()
    if lowered == "gutenberg":
        raise BannedLicenseError(f"VSEC-39 permanently blocked source {source_or_url!r}")
    parsed = urlparse(source_or_url)
    host = (parsed.hostname or "").lower()
    if host:
        validate_source_name(host)
    if host in BANNED_SHORTENER_HOSTS or any(
        host.endswith(f".{banned}") for banned in BANNED_SHORTENER_HOSTS
    ):
        raise BannedLicenseError(f"VSEC-39 permanently blocked URL shortener host {host!r}")


class SourceLead(BaseModel):
    """Normalized story lead returned by Profile 1/2/Trends connectors."""

    model_config = ConfigDict(extra="forbid")

    lead_id: str = Field(min_length=1)
    source_name: str = Field(min_length=1)
    profile_hint: str = Field(min_length=1)
    title: str = Field(min_length=1)
    url: str = Field(min_length=1)
    summary: str = ""
    license_code: str = "PUBLIC-METADATA"
    attribution_line: str | None = None
    is_research_lead_only: bool = False
    published_at: datetime | None = None
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    extra_metadata: dict[str, Any] = Field(default_factory=dict)


class ArchivalMediaCandidate(BaseModel):
    """Commercial-cleared archival visual/audio candidate with VSEC-39 provenance.

    Note: Prior to binary download through `vi-media-fetch` + `vi-intake-parser`,
    `provenance.sha256` holds a deterministic pre-download URL placeholder and
    `content_sha256_verified` is False. Downstream downloaders MUST replace
    `provenance.sha256` with the real content SHA-256 of the verified bytes and set
    `content_sha256_verified=True` before persistence or render (VSEC-38/VSEC-39).
    """

    model_config = ConfigDict(extra="forbid")

    provenance: AssetProvenance
    title: str = Field(min_length=1)
    download_url: str = Field(min_length=1)
    content_sha256_verified: bool = False
    contains_identifiable_person_or_logo: bool = False
    needs_editorial_review: bool = False
    review_flags: list[str] = Field(default_factory=list)


def _placeholder_url_sha256(url_seed: str) -> str:
    """Pre-download placeholder digest derived from URL (not downloaded file content)."""
    return hashlib.sha256(url_seed.encode("utf-8")).hexdigest()


class SourcingHTTPClient:
    """Injectable async HTTP client enforcing PinnedSSRFClient, Squid allowlist, and rate limits."""

    def __init__(
        self,
        *,
        client: httpx.AsyncClient | None = None,
        proxy_url: str | None = None,
        rate_limiter: TokenBucketRateLimiter | None = None,
        allowlist: AbstractSet[str] | None = None,
        resolver: ResolverFn | None = None,
        max_bytes: int = DEFAULT_TEXT_MAX_BYTES,
        user_agent: str = WIKIMEDIA_DEFAULT_USER_AGENT,
    ) -> None:
        self._owns_client = client is None
        self.proxy_url = proxy_url if proxy_url is not None else get_settings().squid_proxy_url
        self.rate_limiter = rate_limiter or TokenBucketRateLimiter()
        self.allowlist = frozenset(d.lower() for d in (allowlist or _load_default_allowlist()))
        self.max_bytes = max_bytes
        self.user_agent = user_agent
        self._client = client
        self._ssrf_client = PinnedSSRFClient(
            allowlist=self.allowlist,
            resolver=resolver,
            client=client,
            proxy_url=self.proxy_url,
            timeout_seconds=20.0,
        )

    async def aclose(self) -> None:
        if self._owns_client and self._client is not None:
            await self._client.aclose()

    async def get_bytes(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        source_name: str | None = None,
    ) -> bytes:
        """Fetch HTTPS URL via PinnedSSRFClient (allowlist, DNS pin, rate limit & stream cap)."""
        if source_name:
            ensure_source_allowed(source_name)
        ensure_source_allowed(url)

        target_url = str(httpx.URL(url, params=params)) if params else url
        parsed = urlparse(target_url)
        if parsed.scheme != "https" or not parsed.hostname:
            raise ValueError(f"Only HTTPS URLs with a valid hostname are allowed: {url!r}")

        await self.rate_limiter.acquire(parsed.hostname)
        merged_headers = {"User-Agent": self.user_agent}
        if headers:
            merged_headers.update(headers)

        result = await self._ssrf_client.fetch(
            target_url,
            max_bytes=self.max_bytes,
            headers=merged_headers,
        )
        if result.status_code >= 400:
            req = httpx.Request("GET", target_url)
            resp = httpx.Response(result.status_code, content=result.body, request=req)
            resp.raise_for_status()
        return result.body

    async def get_json(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        source_name: str | None = None,
    ) -> Any:
        raw = await self.get_bytes(url, params=params, headers=headers, source_name=source_name)
        return httpx.Response(200, content=raw).json()

    async def get_text(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        source_name: str | None = None,
    ) -> str:
        raw = await self.get_bytes(url, params=params, headers=headers, source_name=source_name)
        return raw.decode("utf-8", errors="replace")

    async def get_xml(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        source_name: str | None = None,
    ) -> Any:
        raw = await self.get_bytes(url, params=params, headers=headers, source_name=source_name)
        return DefusedET.fromstring(
            raw,
            forbid_dtd=True,
            forbid_entities=True,
            forbid_external=True,
        )


# ---------------------------------------------------------------------------
# Profile 1 — Tech & AI Visual Explainers
# ---------------------------------------------------------------------------


class HackerNewsConnector:
    """Official Hacker News Firebase API signal connector."""

    BASE_URL = "https://hacker-news.firebaseio.com/v0"

    def __init__(self, http: SourcingHTTPClient) -> None:
        self.http = http

    async def fetch_top_stories(self, limit: int = 10) -> list[SourceLead]:
        ids = await self.http.get_json(f"{self.BASE_URL}/topstories.json", source_name="hn")
        leads: list[SourceLead] = []
        for item_id in ids[:limit]:
            item = await self.http.get_json(
                f"{self.BASE_URL}/item/{item_id}.json", source_name="hn"
            )
            if not isinstance(item, dict) or not item.get("title"):
                continue
            target_url = item.get("url") or f"https://news.ycombinator.com/item?id={item_id}"
            try:
                ensure_source_allowed(target_url)
            except BannedLicenseError:
                continue
            leads.append(
                SourceLead(
                    lead_id=f"hn-{item_id}",
                    source_name="hacker_news",
                    profile_hint="tech_ai_explainers",
                    title=str(item["title"]),
                    url=str(target_url),
                    summary=f"HN score={item.get('score', 0)}",
                    is_research_lead_only=True,
                )
            )
        return leads


class GitHubReleasesConnector:
    """GitHub Releases Atom feed connector parsed safely via defusedxml."""

    def __init__(self, http: SourcingHTTPClient) -> None:
        self.http = http

    async def fetch_releases(self, owner: str, repo: str, limit: int = 5) -> list[SourceLead]:
        url = f"https://github.com/{owner}/{repo}/releases.atom"
        root = await self.http.get_xml(url, source_name="github_releases")
        leads: list[SourceLead] = []
        for entry in root.findall("atom:entry", _ATOM_NS)[:limit]:
            title = (entry.findtext("atom:title", default="", namespaces=_ATOM_NS) or "").strip()
            link_el = entry.find("atom:link", _ATOM_NS)
            href = link_el.attrib.get("href", url) if link_el is not None else url
            entry_id = (
                entry.findtext("atom:id", default=href, namespaces=_ATOM_NS) or href
            ).strip()
            summary = (
                entry.findtext("atom:content", default="", namespaces=_ATOM_NS) or ""
            ).strip()
            if title:
                leads.append(
                    SourceLead(
                        lead_id=f"gh-{_placeholder_url_sha256(entry_id)[:12]}",
                        source_name="github_releases",
                        profile_hint="tech_ai_explainers",
                        title=f"{owner}/{repo}: {title}",
                        url=href,
                        summary=summary[:500],
                    )
                )
        return leads


class ArxivConnector:
    """arXiv Atom API connector enforcing <= 1 req / 3s rate limit (CC0 metadata)."""

    ENDPOINT = "https://export.arxiv.org/api/query"

    def __init__(self, http: SourcingHTTPClient) -> None:
        self.http = http

    async def search_papers(self, query: str, max_results: int = 5) -> list[SourceLead]:
        root = await self.http.get_xml(
            self.ENDPOINT,
            params={"search_query": query, "start": 0, "max_results": max_results},
            source_name="arxiv",
        )
        leads: list[SourceLead] = []
        for entry in root.findall("atom:entry", _ATOM_NS):
            title = " ".join(
                (entry.findtext("atom:title", default="", namespaces=_ATOM_NS) or "").split()
            )
            summary = " ".join(
                (entry.findtext("atom:summary", default="", namespaces=_ATOM_NS) or "").split()
            )
            entry_url = (entry.findtext("atom:id", default="", namespaces=_ATOM_NS) or "").strip()
            if title and entry_url:
                leads.append(
                    SourceLead(
                        lead_id=f"arxiv-{_placeholder_url_sha256(entry_url)[:12]}",
                        source_name="arxiv",
                        profile_hint="tech_ai_explainers",
                        title=title,
                        url=entry_url,
                        summary=summary[:1000],
                        license_code="CC0",
                    )
                )
        return leads


class OpenAlexConnector:
    """OpenAlex CC0 scholarly works connector (<= 30 req/s)."""

    ENDPOINT = "https://api.openalex.org/works"

    def __init__(self, http: SourcingHTTPClient, api_key: str | None = None) -> None:
        self.http = http
        self.api_key = api_key

    async def search_works(self, query: str, per_page: int = 5) -> list[SourceLead]:
        params: dict[str, Any] = {"search": query, "per-page": per_page}
        if self.api_key:
            params["api_key"] = self.api_key
        data = await self.http.get_json(self.ENDPOINT, params=params, source_name="openalex")
        leads: list[SourceLead] = []
        for work in data.get("results", []):
            title = str(work.get("display_name") or "").strip()
            work_id = str(work.get("id") or "")
            if title and work_id:
                leads.append(
                    SourceLead(
                        lead_id=f"oa-{_placeholder_url_sha256(work_id)[:12]}",
                        source_name="openalex",
                        profile_hint="tech_ai_explainers",
                        title=title,
                        url=str(work.get("doi") or work_id),
                        summary=f"Cited by {work.get('cited_by_count', 0)} works",
                        license_code="CC0",
                    )
                )
        return leads


class CrossrefConnector:
    """Crossref Polite Pool DOI metadata connector."""

    ENDPOINT = "https://api.crossref.org/works"

    def __init__(self, http: SourcingHTTPClient, mailto: str = "ops@vi-automation.local") -> None:
        self.http = http
        self.mailto = mailto

    async def search_works(self, query: str, rows: int = 5) -> list[SourceLead]:
        data = await self.http.get_json(
            self.ENDPOINT,
            params={"query": query, "rows": rows, "mailto": self.mailto},
            source_name="crossref",
        )
        leads: list[SourceLead] = []
        for item in data.get("message", {}).get("items", []):
            titles = item.get("title") or []
            title = str(titles[0]).strip() if titles else ""
            doi = str(item.get("DOI") or "")
            if title and doi:
                leads.append(
                    SourceLead(
                        lead_id=f"cr-{_placeholder_url_sha256(doi)[:12]}",
                        source_name="crossref",
                        profile_hint="tech_ai_explainers",
                        title=title,
                        url=f"https://doi.org/{doi}",
                        summary=f"Publisher: {item.get('publisher', 'unknown')}",
                    )
                )
        return leads


class HuggingFaceDailyPapersConnector:
    """Hugging Face Daily Papers API connector."""

    ENDPOINT = "https://huggingface.co/api/daily_papers"

    def __init__(self, http: SourcingHTTPClient) -> None:
        self.http = http

    async def fetch_daily_papers(self, limit: int = 10) -> list[SourceLead]:
        items = await self.http.get_json(self.ENDPOINT, source_name="huggingface_daily_papers")
        leads: list[SourceLead] = []
        for item in items[:limit]:
            paper = item.get("paper") or {}
            paper_id = str(paper.get("id") or "")
            title = str(paper.get("title") or item.get("title") or "").strip()
            if title and paper_id:
                leads.append(
                    SourceLead(
                        lead_id=f"hf-{paper_id}",
                        source_name="huggingface_daily_papers",
                        profile_hint="tech_ai_explainers",
                        title=title,
                        url=f"https://huggingface.co/papers/{paper_id}",
                        summary=str(paper.get("summary") or "")[:800],
                    )
                )
        return leads


class CuratedRSSConnector:
    """Generic RSS/Atom connector for curated first-party blogs using defusedxml."""

    def __init__(self, http: SourcingHTTPClient) -> None:
        self.http = http

    async def fetch_feed(
        self,
        feed_url: str,
        *,
        source_name: str,
        profile_hint: str = "tech_ai_explainers",
        limit: int = 10,
    ) -> list[SourceLead]:
        ensure_source_allowed(source_name)
        ensure_source_allowed(feed_url)
        root = await self.http.get_xml(feed_url, source_name=source_name)
        leads: list[SourceLead] = []
        # Handle RSS <item> and Atom <entry>
        rss_items = root.findall(".//item")
        for item in rss_items[:limit]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            desc = (item.findtext("description") or "").strip()
            if title and link:
                try:
                    ensure_source_allowed(link)
                except BannedLicenseError:
                    continue
                leads.append(
                    SourceLead(
                        lead_id=f"rss-{_placeholder_url_sha256(link)[:12]}",
                        source_name=source_name,
                        profile_hint=profile_hint,
                        title=title,
                        url=link,
                        summary=desc[:800],
                    )
                )
        if not rss_items:
            for entry in root.findall("atom:entry", _ATOM_NS)[:limit]:
                title = (
                    entry.findtext("atom:title", default="", namespaces=_ATOM_NS) or ""
                ).strip()
                link_el = entry.find("atom:link", _ATOM_NS)
                link = link_el.attrib.get("href", "") if link_el is not None else ""
                summary = (
                    entry.findtext("atom:summary", default="", namespaces=_ATOM_NS) or ""
                ).strip()
                if title and link:
                    try:
                        ensure_source_allowed(link)
                    except BannedLicenseError:
                        continue
                    leads.append(
                        SourceLead(
                            lead_id=f"atom-{_placeholder_url_sha256(link)[:12]}",
                            source_name=source_name,
                            profile_hint=profile_hint,
                            title=title,
                            url=link,
                            summary=summary[:800],
                        )
                    )
        return leads


# ---------------------------------------------------------------------------
# Profile 2 — Untold History, Psychology & Science Stories
# ---------------------------------------------------------------------------


class SmithsonianConnector:
    """Smithsonian Open Access connector filtered strictly to CC0 records."""

    ENDPOINT = "https://api.si.edu/openaccess/api/v1.0/search"

    def __init__(self, http: SourcingHTTPClient, api_key: str) -> None:
        self.http = http
        self.api_key = api_key

    async def search_cc0(self, query: str, rows: int = 10) -> list[SourceLead]:
        data = await self.http.get_json(
            self.ENDPOINT,
            params={"q": query, "rows": rows, "api_key": self.api_key},
            source_name="smithsonian",
        )
        leads: list[SourceLead] = []
        for row in data.get("response", {}).get("rows", []):
            usage = str(
                row.get("content", {})
                .get("descriptiveNonRepeating", {})
                .get("metadata_usage", {})
                .get("access", "")
            ).upper()
            if "CC0" not in usage:
                continue
            title = str(row.get("title") or "").strip()
            rec_id = str(row.get("id") or "")
            url = str(
                row.get("content", {}).get("descriptiveNonRepeating", {}).get("record_link")
                or f"https://www.si.edu/object/{rec_id}"
            )
            if title and rec_id:
                leads.append(
                    SourceLead(
                        lead_id=f"si-{rec_id}",
                        source_name="smithsonian",
                        profile_hint="history_psych_stories",
                        title=title,
                        url=url,
                        license_code="CC0",
                    )
                )
        return leads


class LibraryOfCongressConnector:
    """Library of Congress JSON API connector (<= 15 req/min; verifies PD / no restrictions)."""

    ENDPOINT = "https://www.loc.gov/photos/"

    def __init__(self, http: SourcingHTTPClient) -> None:
        self.http = http

    async def search_public_domain(self, query: str, count: int = 10) -> list[SourceLead]:
        data = await self.http.get_json(
            self.ENDPOINT,
            params={"q": query, "fo": "json", "c": count},
            source_name="library_of_congress",
        )
        leads: list[SourceLead] = []
        for item in data.get("results", []):
            rights = " ".join(str(r) for r in (item.get("rights") or [])).lower()
            if "no known restrictions" not in rights and "public domain" not in rights:
                continue
            title = str(item.get("title") or "").strip()
            item_url = str(item.get("url") or item.get("id") or "")
            if title and item_url:
                leads.append(
                    SourceLead(
                        lead_id=f"loc-{_placeholder_url_sha256(item_url)[:12]}",
                        source_name="library_of_congress",
                        profile_hint="history_psych_stories",
                        title=title,
                        url=item_url,
                        license_code="PD",
                    )
                )
        return leads


class PubMedPMCConnector:
    """NCBI PubMed / PMC Open Access Commercial-Use connector (rejects CC BY-NC)."""

    ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
    ESUMMARY_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"

    def __init__(
        self,
        http: SourcingHTTPClient,
        *,
        api_key: str | None = None,
        email: str = "ops@vi-automation.local",
    ) -> None:
        self.http = http
        self.api_key = api_key
        self.email = email

    async def search_pmc_commercial(self, query: str, retmax: int = 5) -> list[SourceLead]:
        commercial_term = f"({query}) AND open access[filter] AND cc by[license]"
        params: dict[str, Any] = {
            "db": "pmc",
            "term": commercial_term,
            "retmax": retmax,
            "retmode": "json",
            "tool": "vi_automation",
            "email": self.email,
        }
        if self.api_key:
            params["api_key"] = self.api_key
        search_res = await self.http.get_json(
            self.ESEARCH_URL, params=params, source_name="pubmed_pmc"
        )
        id_list = search_res.get("esearchresult", {}).get("idlist", [])
        if not id_list:
            return []

        sum_params: dict[str, Any] = {
            "db": "pmc",
            "id": ",".join(id_list),
            "retmode": "json",
            "tool": "vi_automation",
            "email": self.email,
        }
        if self.api_key:
            sum_params["api_key"] = self.api_key
        summary_res = await self.http.get_json(
            self.ESUMMARY_URL, params=sum_params, source_name="pubmed_pmc"
        )
        result_map = summary_res.get("result", {})
        leads: list[SourceLead] = []
        for pmcid in id_list:
            rec = result_map.get(str(pmcid))
            if not isinstance(rec, dict):
                continue
            license_str = str(rec.get("license") or "CC-BY-4.0")
            if "nc" in license_str.lower() or "nd" in license_str.lower():
                continue
            title = str(rec.get("title") or "").strip()
            if title:
                leads.append(
                    SourceLead(
                        lead_id=f"pmc-{pmcid}",
                        source_name="pubmed_pmc",
                        profile_hint="history_psych_stories",
                        title=title,
                        url=f"https://pmc.ncbi.nlm.nih.gov/articles/PMC{pmcid}/",
                        license_code="CC-BY-4.0",
                        attribution_line=f"PMC{pmcid} ({license_str})",
                    )
                )
        return leads


class WorldBankOWIDConnector:
    """World Bank JSON & Our World in Data CSV connector attaching CC BY 4.0 attribution."""

    def __init__(self, http: SourcingHTTPClient) -> None:
        self.http = http

    async def fetch_worldbank_indicator(
        self, country_iso: str, indicator: str
    ) -> list[dict[str, Any]]:
        url = f"https://api.worldbank.org/v2/country/{country_iso}/indicator/{indicator}"
        payload = await self.http.get_json(url, params={"format": "json"}, source_name="world_bank")
        if not isinstance(payload, list) or len(payload) < 2 or not isinstance(payload[1], list):
            return []
        return [
            {
                "date": row.get("date"),
                "value": row.get("value"),
                "attribution": "Data: World Bank Open Data (CC BY 4.0)",
            }
            for row in payload[1]
            if row.get("value") is not None
        ]

    async def fetch_owid_csv(self, slug: str) -> tuple[list[dict[str, str]], str]:
        url = f"https://ourworldindata.org/grapher/{slug}.csv"
        raw_csv = await self.http.get_text(url, source_name="our_world_in_data")
        reader = csv.DictReader(io.StringIO(raw_csv))
        rows = list(reader)
        attribution = f"Data: Our World in Data ({slug}, CC BY 4.0)"
        return rows, attribution


class WikimediaCoreRESTConnector:
    """Wikimedia Core REST API (w/rest.php/v1/) lead connector with mandatory User-Agent."""

    def __init__(
        self,
        http: SourcingHTTPClient,
        *,
        user_agent: str = WIKIMEDIA_DEFAULT_USER_AGENT,
    ) -> None:
        if "http://" not in user_agent and "https://" not in user_agent and "@" not in user_agent:
            raise ValueError(
                "Wikimedia User-Agent must include a contact URL or email per Foundation policy"
            )
        self.http = http
        self.user_agent = user_agent

    async def fetch_page_lead(self, title: str, *, lang: str = "en") -> SourceLead:
        slug = title.replace(" ", "_")
        # Always use modern Core REST API w/rest.php/v1/, never deprecated rest_v1.
        url = f"https://{lang}.wikipedia.org/w/rest.php/v1/page/{slug}/bare"
        data = await self.http.get_json(
            url,
            headers={"User-Agent": self.user_agent},
            source_name="wikimedia_core_rest",
        )
        return SourceLead(
            lead_id=f"wiki-{data.get('id', slug)}",
            source_name="wikimedia_core_rest",
            profile_hint="history_psych_stories",
            title=str(data.get("title") or title),
            url=f"https://{lang}.wikipedia.org/wiki/{slug}",
            summary="Research lead only (CC BY-SA — follow citations to primary sources).",
            license_code="RESEARCH-LEAD-ONLY",
            is_research_lead_only=True,
        )


class GoogleTrendsRSSConnector:
    """Official Google Trends public RSS connector (replaces archived unofficial scrapers)."""

    def __init__(self, http: SourcingHTTPClient) -> None:
        self.http = http

    async def fetch_trending(self, geo: str = "US", limit: int = 10) -> list[SourceLead]:
        url = f"https://trends.google.com/trending/rss?geo={geo}"
        root = await self.http.get_xml(url, source_name="google_trends_rss")
        leads: list[SourceLead] = []
        for item in root.findall(".//item")[:limit]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or url).strip()
            if title:
                leads.append(
                    SourceLead(
                        lead_id=f"gtrends-{geo}-{_placeholder_url_sha256(title)[:10]}",
                        source_name="google_trends_rss",
                        profile_hint="history_psych_stories",
                        title=title,
                        url=link,
                        is_research_lead_only=True,
                    )
                )
        return leads


class YouTubeTrendingConnector:
    """YouTube Data API v3 videos.list(chart=mostPopular) with 30-day cache TTL enforcement."""

    ENDPOINT = "https://www.googleapis.com/youtube/v3/videos"

    def __init__(self, http: SourcingHTTPClient, api_key: str) -> None:
        self.http = http
        self.api_key = api_key

    async def fetch_most_popular(
        self,
        *,
        region_code: str = "US",
        max_results: int = 10,
    ) -> list[SourceLead]:
        data = await self.http.get_json(
            self.ENDPOINT,
            params={
                "part": "snippet,statistics",
                "chart": "mostPopular",
                "regionCode": region_code,
                "maxResults": max_results,
                "key": self.api_key,
            },
            source_name="youtube_most_popular",
        )
        now = datetime.now(UTC)
        leads: list[SourceLead] = []
        for item in data.get("items", []):
            vid = str(item.get("id") or "")
            snippet = item.get("snippet") or {}
            title = str(snippet.get("title") or "").strip()
            if vid and title:
                leads.append(
                    SourceLead(
                        lead_id=f"yt-{vid}",
                        source_name="youtube_most_popular",
                        profile_hint="tech_ai_explainers",
                        title=title,
                        url=f"https://www.youtube.com/watch?v={vid}",
                        is_research_lead_only=True,
                        fetched_at=now,
                        extra_metadata={"cache_ttl_seconds": YOUTUBE_CACHE_TTL_SECONDS},
                    )
                )
        return leads

    @staticmethod
    def assert_lead_within_ttl(lead: SourceLead, *, now: datetime | None = None) -> None:
        """Enforce YouTube API Section III.E.4 30-day cache expiration policy."""
        if not is_cache_entry_fresh(
            lead.fetched_at, max_ttl_seconds=YOUTUBE_CACHE_TTL_SECONDS, now=now
        ):
            raise CacheTTLError(
                f"YouTube lead {lead.lead_id} cached at {lead.fetched_at.isoformat()} "
                "exceeded mandatory 30-day TTL and must be refreshed or purged"
            )


# ---------------------------------------------------------------------------
# Archival Media Connectors (Strict VSEC-39 License Filtering)
# ---------------------------------------------------------------------------


class WikimediaCommonsMediaConnector:
    """Wikimedia Commons fetcher allowing ONLY PD / CC0 / CC-BY (rejects CC BY-SA/NC/ND)."""

    ENDPOINT = "https://commons.wikimedia.org/w/api.php"

    def __init__(
        self,
        http: SourcingHTTPClient,
        *,
        user_agent: str = WIKIMEDIA_DEFAULT_USER_AGENT,
    ) -> None:
        self.http = http
        self.user_agent = user_agent

    async def search_images(self, query: str, limit: int = 10) -> list[ArchivalMediaCandidate]:
        data = await self.http.get_json(
            self.ENDPOINT,
            params={
                "action": "query",
                "format": "json",
                "generator": "search",
                "gsrsearch": query,
                "gsrnamespace": 6,
                "gsrlimit": limit,
                "prop": "imageinfo",
                "iiprop": "url|extmetadata",
            },
            headers={"User-Agent": self.user_agent},
            source_name="wikimedia_commons",
        )
        pages = data.get("query", {}).get("pages", {})
        candidates: list[ArchivalMediaCandidate] = []
        for page in pages.values():
            infos = page.get("imageinfo") or []
            if not infos:
                continue
            info = infos[0]
            ext = info.get("extmetadata") or {}
            raw_license = str(ext.get("LicenseShortName", {}).get("value", "")).strip()
            mapped = _resolve_wikimedia_license(raw_license)
            if mapped is None:
                continue
            license_code, attr_required = mapped
            img_url = str(info.get("url") or "")
            raw_artist = str(ext.get("Artist", {}).get("value", "Unknown"))
            artist = _strip_html_text(raw_artist) or "Unknown"
            title = str(page.get("title") or "Wikimedia Asset")
            if not img_url:
                continue
            prov = AssetProvenance(
                asset_id=f"wmc-{page.get('pageid', _placeholder_url_sha256(img_url)[:8])}",
                source_name="wikimedia_commons",
                source_url=img_url,
                license_code=license_code,
                sha256=_placeholder_url_sha256(img_url),
                commercial_cleared=True,
                share_alike_required=False,
                attribution_required=attr_required,
                attribution_text=(
                    f"{title} by {artist} via Wikimedia Commons ({license_code})"
                    if attr_required
                    else None
                ),
            )
            validate_asset_provenance(prov)
            candidates.append(
                ArchivalMediaCandidate(
                    provenance=prov,
                    title=title,
                    download_url=img_url,
                    content_sha256_verified=False,
                )
            )
        return candidates


class NASAMediaConnector:
    """NASA Image & Video Library connector flagging logos, astronauts, and partner media."""

    ENDPOINT = "https://images-api.nasa.gov/search"

    def __init__(self, http: SourcingHTTPClient) -> None:
        self.http = http

    async def search_media(
        self, query: str, media_type: str = "image"
    ) -> list[ArchivalMediaCandidate]:
        data = await self.http.get_json(
            self.ENDPOINT,
            params={"q": query, "media_type": media_type},
            source_name="nasa_images",
        )
        items = data.get("collection", {}).get("items", [])
        candidates: list[ArchivalMediaCandidate] = []
        for item in items:
            meta_list = item.get("data") or []
            links = item.get("links") or []
            if not meta_list or not links:
                continue
            meta = meta_list[0]
            nasa_id = str(meta.get("nasa_id") or "")
            title = str(meta.get("title") or nasa_id)
            description = str(meta.get("description") or "")
            secondary_creator = str(meta.get("secondary_creator") or "")
            keywords = " ".join(str(k) for k in (meta.get("keywords") or []))
            combined_text = f"{title} {description} {secondary_creator} {keywords}"

            flags: list[str] = []
            if secondary_creator.strip():
                flags.append(f"secondary_creator:{secondary_creator.strip()}")
            for match in _NASA_FLAG_RE.finditer(combined_text):
                token = match.group(0).lower()
                if token not in flags:
                    flags.append(token)

            href = str(links[0].get("href") or "")
            if not nasa_id or not href:
                continue

            flagged = bool(flags)
            prov = AssetProvenance(
                asset_id=f"nasa-{nasa_id}",
                source_name="nasa_images",
                source_url=href,
                license_code="US-GOV-PD",
                sha256=_placeholder_url_sha256(f"nasa:{nasa_id}:{href}"),
                commercial_cleared=True,
                share_alike_required=False,
                attribution_required=False,
                attribution_text=f"NASA ({nasa_id})",
            )
            validate_asset_provenance(prov)
            candidates.append(
                ArchivalMediaCandidate(
                    provenance=prov,
                    title=title,
                    download_url=href,
                    contains_identifiable_person_or_logo=flagged,
                    needs_editorial_review=flagged,
                    review_flags=flags,
                )
            )
        return candidates


class OpenverseMediaConnector:
    """Openverse API connector hard-filtered strictly to license=cc0,pdm,by."""

    BASE_URL = "https://api.openverse.org/v1"
    ALLOWED_LICENSES = frozenset({"cc0", "pdm", "by"})

    def __init__(self, http: SourcingHTTPClient, bearer_token: str | None = None) -> None:
        self.http = http
        self.bearer_token = bearer_token

    async def search(
        self,
        query: str,
        *,
        media_kind: str = "images",
        page_size: int = 10,
    ) -> list[ArchivalMediaCandidate]:
        if media_kind not in {"images", "audio"}:
            raise ValueError(f"Unsupported Openverse media_kind: {media_kind!r}")
        headers = {"Authorization": f"Bearer {self.bearer_token}"} if self.bearer_token else None
        data = await self.http.get_json(
            f"{self.BASE_URL}/{media_kind}/",
            params={"q": query, "license": "cc0,pdm,by", "page_size": page_size},
            headers=headers,
            source_name="openverse",
        )
        candidates: list[ArchivalMediaCandidate] = []
        for item in data.get("results", []):
            lic = str(item.get("license") or "").lower().strip()
            if lic not in self.ALLOWED_LICENSES:
                continue
            license_code = {"cc0": "CC0", "pdm": "PDM", "by": "CC-BY-4.0"}[lic]
            url = str(item.get("url") or "")
            if not url:
                continue
            creator = str(item.get("creator") or "Unknown")
            title = str(item.get("title") or item.get("id") or "Openverse Asset")
            prov = AssetProvenance(
                asset_id=f"ov-{item.get('id', _placeholder_url_sha256(url)[:10])}",
                source_name="openverse",
                source_url=str(item.get("foreign_landing_url") or url),
                license_code=license_code,
                sha256=_placeholder_url_sha256(url),
                commercial_cleared=True,
                share_alike_required=False,
                attribution_required=(lic == "by"),
                attribution_text=(
                    f"{title} by {creator} via Openverse ({license_code})" if lic == "by" else None
                ),
                is_audio=(media_kind == "audio"),
                content_id_claim_free=True,
            )
            validate_asset_provenance(prov)
            candidates.append(
                ArchivalMediaCandidate(provenance=prov, title=title, download_url=url)
            )
        return candidates


class PexelsMediaConnector:
    """Pexels commercial visual/B-roll connector (<= 200 req/hr)."""

    PHOTO_ENDPOINT = "https://api.pexels.com/v1/search"
    VIDEO_ENDPOINT = "https://api.pexels.com/videos/search"

    def __init__(self, http: SourcingHTTPClient, api_key: str) -> None:
        self.http = http
        self.api_key = api_key

    async def search_photos(self, query: str, per_page: int = 10) -> list[ArchivalMediaCandidate]:
        data = await self.http.get_json(
            self.PHOTO_ENDPOINT,
            params={"query": query, "per_page": per_page},
            headers={"Authorization": self.api_key},
            source_name="pexels",
        )
        candidates: list[ArchivalMediaCandidate] = []
        for photo in data.get("photos", []):
            src = photo.get("src") or {}
            img_url = str(src.get("original") or src.get("large2x") or "")
            if not img_url:
                continue
            pid = str(photo.get("id") or _placeholder_url_sha256(img_url)[:10])
            alt = str(photo.get("alt") or f"Pexels photo {pid}")
            prov = AssetProvenance(
                asset_id=f"pexels-photo-{pid}",
                source_name="pexels",
                source_url=str(photo.get("url") or img_url),
                license_code="PEXELS",
                sha256=_placeholder_url_sha256(img_url),
                commercial_cleared=True,
                share_alike_required=False,
                attribution_required=False,
                attribution_text=f"Photo by {photo.get('photographer', 'Pexels')} on Pexels",
            )
            validate_asset_provenance(prov)
            candidates.append(
                ArchivalMediaCandidate(provenance=prov, title=alt, download_url=img_url)
            )
        return candidates
