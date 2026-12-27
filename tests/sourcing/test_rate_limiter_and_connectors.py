"""Tests for deterministic rate limiter, YouTube 30-day TTL, and Profile 1/2/Media connectors."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
import pytest

from vi_automation.compliance.licenses import BannedLicenseError
from vi_automation.security.ssrf import (
    DomainNotAllowedError,
    PayloadTooLargeError,
    SSRFError,
)
from vi_automation.sourcing.connectors import (
    ArxivConnector,
    CrossrefConnector,
    CuratedRSSConnector,
    GitHubReleasesConnector,
    GoogleTrendsRSSConnector,
    HackerNewsConnector,
    HuggingFaceDailyPapersConnector,
    LibraryOfCongressConnector,
    NASAMediaConnector,
    OpenAlexConnector,
    OpenverseMediaConnector,
    PexelsMediaConnector,
    PubMedPMCConnector,
    SmithsonianConnector,
    SourceLead,
    SourcingHTTPClient,
    WikimediaCommonsMediaConnector,
    WikimediaCoreRESTConnector,
    WorldBankOWIDConnector,
    YouTubeTrendingConnector,
    ensure_source_allowed,
)
from vi_automation.sourcing.rate_limiter import (
    CacheTTLError,
    RateLimitExceededError,
    TokenBucketRateLimiter,
)


class _FakeClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.now = start
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


async def test_rate_limiter_enforces_arxiv_loc_openalex_wikimedia_pexels_limits() -> None:
    clock = _FakeClock()
    limiter = TokenBucketRateLimiter(clock=clock, sleeper=clock.sleep)

    # arXiv: <= 1 req / 3s
    waited_1 = await limiter.acquire("export.arxiv.org")
    waited_2 = await limiter.acquire("export.arxiv.org")
    assert waited_1 == 0.0
    assert waited_2 == pytest.approx(3.0, abs=1e-6)

    # Library of Congress: <= 15 req/min (min_interval=4.0s)
    limiter.try_acquire("www.loc.gov")
    with pytest.raises(RateLimitExceededError) as exc_loc:
        limiter.try_acquire("www.loc.gov")
    assert exc_loc.value.retry_after_s == pytest.approx(4.0, abs=1e-6)

    # OpenAlex: burst up to 30 req/s succeeds immediately
    for _ in range(30):
        limiter.try_acquire("api.openalex.org")
    with pytest.raises(RateLimitExceededError):
        limiter.try_acquire("api.openalex.org")

    # Wikimedia: 200 req/min with 0.3s pacing
    assert limiter.rule_for("en.wikipedia.org").refill_per_second == pytest.approx(200.0 / 60.0)
    # Pexels: 200 req/hr
    assert limiter.rule_for("api.pexels.com").refill_per_second == pytest.approx(200.0 / 3600.0)


def test_youtube_most_popular_30_day_cache_ttl() -> None:
    limiter = TokenBucketRateLimiter()
    now = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)

    fresh_lead = SourceLead(
        lead_id="yt-1",
        source_name="youtube_most_popular",
        profile_hint="tech_ai_explainers",
        title="Fresh Video",
        url="https://www.youtube.com/watch?v=1",
        fetched_at=now - timedelta(days=29),
    )
    YouTubeTrendingConnector.assert_lead_within_ttl(fresh_lead, now=now)
    limiter.enforce_cache_ttl("www.googleapis.com", fresh_lead.fetched_at, now=now)

    stale_lead = fresh_lead.model_copy(update={"fetched_at": now - timedelta(days=31)})
    with pytest.raises(CacheTTLError):
        YouTubeTrendingConnector.assert_lead_within_ttl(stale_lead, now=now)
    with pytest.raises(CacheTTLError):
        limiter.enforce_cache_ttl("www.googleapis.com", stale_lead.fetched_at, now=now)


@pytest.mark.parametrize(
    "banned",
    [
        "reddit",
        "reddit_free",
        "https://oauth.reddit.com/r/programming/top",
        "https://www.reddit.com/r/history.json",
        "pytrends",
        "gutenberg.org",
        "https://www.gutenberg.org/ebooks/1342",
        "pixabay_audio",
    ],
)
def test_banned_sources_hard_blocked(banned: str) -> None:
    with pytest.raises(BannedLicenseError):
        ensure_source_allowed(banned)


async def test_profile1_connectors_with_mock_transport() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "topstories.json" in url:
            return httpx.Response(200, json=[101, 102])
        if "item/101.json" in url:
            return httpx.Response(
                200, json={"title": "Clean Paper", "url": "https://arxiv.org/abs/1", "score": 250}
            )
        if "item/102.json" in url:
            # Reddit link from HN must be skipped automatically!
            return httpx.Response(
                200,
                json={
                    "title": "Reddit Thread",
                    "url": "https://www.reddit.com/r/tech",
                    "score": 99,
                },
            )
        if "releases.atom" in url:
            xml = (
                '<feed xmlns="http://www.w3.org/2005/Atom">'
                "<entry><id>tag:gh:1</id><title>v2.0.0</title>"
                '<link href="https://github.com/org/repo/releases/tag/v2.0.0"/>'
                "<content>Fast release</content></entry></feed>"
            )
            return httpx.Response(200, text=xml)
        if "export.arxiv.org" in url:
            xml = (
                '<feed xmlns="http://www.w3.org/2005/Atom">'
                "<entry><id>https://arxiv.org/abs/2503.18813</id>"
                "<title>CaMeL Defense</title><summary>Dual LLM isolation.</summary></entry></feed>"
            )
            return httpx.Response(200, text=xml)
        if "api.openalex.org" in url:
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "id": "https://openalex.org/W1",
                            "display_name": "OpenAlex Study",
                            "doi": "https://doi.org/10.1000/test",
                            "cited_by_count": 42,
                        }
                    ]
                },
            )
        if "api.crossref.org" in url:
            return httpx.Response(
                200,
                json={
                    "message": {
                        "items": [
                            {"title": ["Crossref Paper"], "DOI": "10.1000/cr1", "publisher": "ACM"}
                        ]
                    }
                },
            )
        if "daily_papers" in url:
            return httpx.Response(
                200,
                json=[{"paper": {"id": "2503.18813", "title": "HF Paper", "summary": "Great"}}],
            )
        if "blog.cloudflare.com" in url:
            rss = (
                "<rss><channel><item><title>QUIC Deep Dive</title>"
                "<link>https://blog.cloudflare.com/quic</link>"
                "<description>Packets explained</description></item></channel></rss>"
            )
            return httpx.Response(200, text=rss)
        return httpx.Response(404)

    clock = _FakeClock()
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as raw_client:
        http = SourcingHTTPClient(
            client=raw_client,
            rate_limiter=TokenBucketRateLimiter(clock=clock, sleeper=clock.sleep),
            resolver=lambda _host: ["93.184.216.34"],
        )
        hn_leads = await HackerNewsConnector(http).fetch_top_stories(limit=2)
        assert len(hn_leads) == 1
        assert hn_leads[0].title == "Clean Paper"

        gh_leads = await GitHubReleasesConnector(http).fetch_releases("org", "repo")
        assert gh_leads[0].title == "org/repo: v2.0.0"

        arxiv_leads = await ArxivConnector(http).search_papers("prompt injection")
        assert arxiv_leads[0].license_code == "CC0"

        oa_leads = await OpenAlexConnector(http).search_works("prompt injection")
        assert oa_leads[0].license_code == "CC0"

        cr_leads = await CrossrefConnector(http).search_works("prompt injection")
        assert cr_leads[0].url == "https://doi.org/10.1000/cr1"

        hf_leads = await HuggingFaceDailyPapersConnector(http).fetch_daily_papers()
        assert hf_leads[0].lead_id == "hf-2503.18813"

        rss_leads = await CuratedRSSConnector(http).fetch_feed(
            "https://blog.cloudflare.com/rss/", source_name="cloudflare_blog"
        )
        assert rss_leads[0].title == "QUIC Deep Dive"


async def test_profile2_and_archival_media_license_filters() -> None:
    seen_ua: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "en.wikipedia.org" in url:
            seen_ua.append(request.headers.get("User-Agent", ""))
            assert "/w/rest.php/v1/" in url
            return httpx.Response(200, json={"id": 77, "title": "Antikythera mechanism"})
        if "api.si.edu" in url:
            return httpx.Response(
                200,
                json={
                    "response": {
                        "rows": [
                            {
                                "id": "cc0-1",
                                "title": "Historic Astrolabe",
                                "content": {
                                    "descriptiveNonRepeating": {
                                        "metadata_usage": {"access": "CC0"},
                                        "record_link": "https://www.si.edu/object/cc0-1",
                                    }
                                },
                            },
                            {
                                "id": "restricted-2",
                                "title": "Restricted Photo",
                                "content": {
                                    "descriptiveNonRepeating": {
                                        "metadata_usage": {"access": "Usage conditions apply"}
                                    }
                                },
                            },
                        ]
                    }
                },
            )
        if "www.loc.gov" in url:
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "title": "1903 Wright Flyer",
                            "url": "https://www.loc.gov/item/1903/",
                            "rights": ["No known restrictions on publication."],
                        },
                        {
                            "title": "Copyrighted Poster",
                            "url": "https://www.loc.gov/item/1999/",
                            "rights": ["Publication may be restricted."],
                        },
                    ]
                },
            )
        if "esearch.fcgi" in url:
            return httpx.Response(200, json={"esearchresult": {"idlist": ["100", "200"]}})
        if "esummary.fcgi" in url:
            return httpx.Response(
                200,
                json={
                    "result": {
                        "100": {"title": "Cognitive Bias Study", "license": "CC-BY-4.0"},
                        "200": {"title": "NC Study", "license": "CC-BY-NC-4.0"},
                    }
                },
            )
        if "api.worldbank.org" in url:
            return httpx.Response(200, json=[{}, [{"date": "2025", "value": 42.5}]])
        if "ourworldindata.org" in url:
            return httpx.Response(200, text="Entity,Year,Value\nWorld,2025,88\n")
        if "trends.google.com" in url:
            rss = "<rss><channel><item><title>Solar Eclipse</title><link>https://trends.google.com/1</link></item></channel></rss>"
            return httpx.Response(200, text=rss)
        if "commons.wikimedia.org" in url:
            return httpx.Response(
                200,
                json={
                    "query": {
                        "pages": {
                            "1": {
                                "pageid": 1,
                                "title": "File:Clean_PD.jpg",
                                "imageinfo": [
                                    {
                                        "url": "https://upload.wikimedia.org/pd.jpg",
                                        "extmetadata": {
                                            "LicenseShortName": {"value": "Public domain"},
                                            "Artist": {"value": "Archivist"},
                                        },
                                    }
                                ],
                            },
                            "2": {
                                "pageid": 2,
                                "title": "File:Viral_SA.jpg",
                                "imageinfo": [
                                    {
                                        "url": "https://upload.wikimedia.org/sa.jpg",
                                        "extmetadata": {
                                            "LicenseShortName": {"value": "CC BY-SA 4.0"},
                                            "Artist": {"value": "Someone"},
                                        },
                                    }
                                ],
                            },
                            "3": {
                                "pageid": 3,
                                "title": "File:Apollo_NASA.jpg",
                                "imageinfo": [
                                    {
                                        "url": "https://upload.wikimedia.org/apollo.jpg",
                                        "extmetadata": {
                                            "LicenseShortName": {"value": "Public domain NASA"},
                                            "Artist": {"value": "NASA"},
                                        },
                                    }
                                ],
                            },
                            "4": {
                                "pageid": 4,
                                "title": "File:ESA_Rover.jpg",
                                "imageinfo": [
                                    {
                                        "url": "https://upload.wikimedia.org/esa.jpg",
                                        "extmetadata": {
                                            "LicenseShortName": {"value": "CC BY 4.0 (ESA)"},
                                            "Artist": {
                                                "value": '<a href="https://esa.int">Jane Doe</a>'
                                            },
                                        },
                                    }
                                ],
                            },
                        }
                    }
                },
            )
        if "images-api.nasa.gov" in url:
            return httpx.Response(
                200,
                json={
                    "collection": {
                        "items": [
                            {
                                "data": [
                                    {
                                        "nasa_id": "PIA001",
                                        "title": "Mars Horizon",
                                        "description": "Rover panorama",
                                    }
                                ],
                                "links": [{"href": "https://images-assets.nasa.gov/PIA001.jpg"}],
                            },
                            {
                                "data": [
                                    {
                                        "nasa_id": "PIA002",
                                        "title": "NASA Meatball Logo with Astronaut",
                                        "description": "Crew portrait",
                                        "secondary_creator": "ESA",
                                    }
                                ],
                                "links": [{"href": "https://images-assets.nasa.gov/PIA002.jpg"}],
                            },
                        ]
                    }
                },
            )
        if "api.openverse.org" in url:
            assert request.url.params.get("license") == "cc0,pdm,by"
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "id": "ov1",
                            "title": "Clean CC0",
                            "license": "cc0",
                            "url": "https://cdn.example.org/ov1.jpg",
                        },
                        {
                            "id": "ov2",
                            "title": "Leaked SA",
                            "license": "by-sa",
                            "url": "https://cdn.example.org/ov2.jpg",
                        },
                    ]
                },
            )
        if "api.pexels.com" in url:
            return httpx.Response(
                200,
                json={
                    "photos": [
                        {
                            "id": 99,
                            "alt": "City Skyline",
                            "photographer": "Alex",
                            "url": "https://www.pexels.com/photo/99/",
                            "src": {"original": "https://images.pexels.com/photos/99.jpg"},
                        }
                    ]
                },
            )
        return httpx.Response(404)

    clock = _FakeClock()
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as raw_client:
        http = SourcingHTTPClient(
            client=raw_client,
            rate_limiter=TokenBucketRateLimiter(clock=clock, sleeper=clock.sleep),
            resolver=lambda _host: ["93.184.216.34"],
        )

        # Wikimedia Core REST requires descriptive User-Agent
        with pytest.raises(ValueError, match="User-Agent"):
            WikimediaCoreRESTConnector(http, user_agent="python-httpx/0.28")
        wiki_lead = await WikimediaCoreRESTConnector(http).fetch_page_lead("Antikythera mechanism")
        assert wiki_lead.is_research_lead_only is True
        assert "@" in seen_ua[0]

        si = await SmithsonianConnector(http, api_key="test").search_cc0("astrolabe")
        assert [x.lead_id for x in si] == ["si-cc0-1"]

        loc = await LibraryOfCongressConnector(http).search_public_domain("wright")
        assert len(loc) == 1 and loc[0].license_code == "PD"

        pmc = await PubMedPMCConnector(http).search_pmc_commercial("bias")
        assert [x.lead_id for x in pmc] == ["pmc-100"]

        wb = await WorldBankOWIDConnector(http).fetch_worldbank_indicator("USA", "NY.GDP")
        assert wb[0]["value"] == 42.5 and "CC BY 4.0" in wb[0]["attribution"]
        owid_rows, owid_attr = await WorldBankOWIDConnector(http).fetch_owid_csv("literacy")
        assert owid_rows[0]["Entity"] == "World" and "CC BY 4.0" in owid_attr

        trends = await GoogleTrendsRSSConnector(http).fetch_trending()
        assert trends[0].title == "Solar Eclipse"

        # Wikimedia Commons drops CC BY-SA, accepts "Public domain NASA" / "CC BY 4.0 (ESA)",
        # and strips HTML tags from Artist metadata.
        wmc = await WikimediaCommonsMediaConnector(http).search_images("astrolabe")
        assert len(wmc) == 3
        by_id = {c.provenance.asset_id: c for c in wmc}
        assert by_id["wmc-1"].provenance.license_code == "PD"
        assert by_id["wmc-3"].provenance.license_code == "PD"
        assert by_id["wmc-4"].provenance.license_code == "CC-BY-4.0"
        assert by_id["wmc-4"].provenance.attribution_text is not None
        assert "<a " not in by_id["wmc-4"].provenance.attribution_text
        assert "Jane Doe" in by_id["wmc-4"].provenance.attribution_text
        assert all(c.content_sha256_verified is False for c in wmc)

        # NASA flags logos/astronauts/secondary creators
        nasa = await NASAMediaConnector(http).search_media("mars")
        assert len(nasa) == 2
        assert nasa[0].contains_identifiable_person_or_logo is False
        assert nasa[1].contains_identifiable_person_or_logo is True
        assert nasa[1].needs_editorial_review is True
        assert any("secondary_creator" in f for f in nasa[1].review_flags)

        # Openverse drops by-sa
        ov = await OpenverseMediaConnector(http).search("clock")
        assert len(ov) == 1 and ov[0].provenance.license_code == "CC0"

        pexels = await PexelsMediaConnector(http, api_key="k").search_photos("city")
        assert len(pexels) == 1 and pexels[0].provenance.license_code == "PEXELS"
        assert pexels[0].content_sha256_verified is False


async def test_sourcing_http_client_enforces_ssrf_allowlist_and_stream_cap() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "oversized" in str(request.url):
            return httpx.Response(200, content=b"X" * 2048)
        return httpx.Response(200, content=b"ok")

    clock = _FakeClock()
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as raw_client:
        http = SourcingHTTPClient(
            client=raw_client,
            rate_limiter=TokenBucketRateLimiter(clock=clock, sleeper=clock.sleep),
            resolver=lambda _host: ["93.184.216.34"],
            max_bytes=512,
        )
        # Rogue non-allowlisted host is blocked before any socket/request opens
        with pytest.raises(DomainNotAllowedError):
            await http.get_bytes("https://evil-unapproved.example.invalid/feed.xml")

        # Raw IP / cloud metadata / internal Squid IP literal is blocked by SSRF guard
        with pytest.raises(SSRFError):
            await http.get_bytes("https://169.254.169.254/latest/meta-data/")
        with pytest.raises(SSRFError):
            await http.get_bytes("https://10.250.10.2/status")

        # Streamed body exceeding max_bytes raises PayloadTooLargeError
        with pytest.raises(PayloadTooLargeError):
            await http.get_bytes("https://blog.cloudflare.com/oversized")

        # DNS resolving to RFC1918 private IP is blocked even for an allowlisted hostname
        private_http = SourcingHTTPClient(
            client=raw_client,
            rate_limiter=TokenBucketRateLimiter(clock=clock, sleeper=clock.sleep),
            resolver=lambda _host: ["10.250.10.2"],
        )
        with pytest.raises(SSRFError):
            await private_http.get_bytes("https://blog.cloudflare.com/rss/")
