"""Tests for DNS-pinned SSRF guard, allowlists, redirect chains, and byte caps (VSEC-21)."""

from __future__ import annotations

import httpx
import pytest

from vi_automation.security.ssrf import (
    DomainNotAllowedError,
    PayloadTooLargeError,
    PinnedSSRFClient,
    RedirectLimitError,
    SSRFError,
    domain_matches_allowlist,
    is_public_unicast_ip,
    validate_and_pin_url,
    validate_redirect_chain,
)


@pytest.mark.parametrize(
    ("ip", "expected"),
    [
        ("93.184.216.34", True),
        ("1.1.1.1", True),
        ("2606:2800:220:1:248:1893:25c8:1946", True),
        ("127.0.0.1", False),
        ("10.0.0.5", False),
        ("10.250.10.2", False),
        ("10.250.20.2", False),
        ("172.16.0.1", False),
        ("192.168.1.10", False),
        ("100.64.0.1", False),  # Tailscale CGNAT
        ("100.127.255.254", False),  # Tailscale CGNAT upper bound
        ("169.254.169.254", False),  # Cloud metadata
        (".".join(["0", "0", "0", "0"]), False),
        ("224.0.0.1", False),
        ("::1", False),
        ("fc00::1", False),
        ("fd7a:115c:a1e0::1", False),  # Tailscale IPv6 ULA
        ("fe80::1", False),
        ("::ffff:127.0.0.1", False),  # IPv4-mapped loopback
        ("::ffff:169.254.169.254", False),  # IPv4-mapped metadata
        ("not-an-ip", False),
    ],
)
def test_is_public_unicast_ip(ip: str, expected: bool) -> None:
    assert is_public_unicast_ip(ip) is expected


def test_domain_matches_allowlist_exact_and_suffix() -> None:
    allow = frozenset({"api.openalex.org", ".arxiv.org"})
    assert domain_matches_allowlist("api.openalex.org", allow)
    assert not domain_matches_allowlist("evil.api.openalex.org", allow)
    assert domain_matches_allowlist("arxiv.org", allow)
    assert domain_matches_allowlist("export.arxiv.org", allow)
    assert not domain_matches_allowlist("notarxiv.org", allow)
    assert not domain_matches_allowlist("api.openalex.org", frozenset())


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://api.openalex.org/works",  # non-HTTPS
        "file:///etc/passwd",
        "https://user:pass@api.openalex.org/works",  # userinfo
        "https://api.openalex.org:8443/works",  # non-443 port
        "https://127.0.0.1/admin",  # raw IPv4 literal
        "https://169.254.169.254/latest/meta-data/",  # metadata literal
        "https://[::1]/",  # raw IPv6 literal
        "https://api.openalex.org/\r\nInjected: yes",  # control chars
    ],
)
def test_validate_and_pin_url_rejects_unsafe_urls(bad_url: str) -> None:
    with pytest.raises(SSRFError):
        validate_and_pin_url(
            bad_url,
            allowlist={"api.openalex.org"},
            resolver=lambda _h: ["93.184.216.34"],
        )


def test_validate_and_pin_url_blocks_private_dns_rebinding() -> None:
    # Even if first IP is public, any private/Tailscale/metadata IP in the answer fails closed.
    with pytest.raises(SSRFError, match="blocked non-public IP"):
        validate_and_pin_url(
            "https://api.openalex.org/works",
            allowlist={"api.openalex.org"},
            resolver=lambda _h: ["93.184.216.34", "100.64.0.12"],
        )


def test_validate_and_pin_url_blocks_unlisted_domain() -> None:
    with pytest.raises(DomainNotAllowedError):
        validate_and_pin_url(
            "https://oauth.reddit.com/r/all",
            allowlist={"api.openalex.org"},
            resolver=lambda _h: ["93.184.216.34"],
        )


def test_validate_redirect_chain_enforces_max_hops() -> None:
    allow = {"a.example.org", "b.example.org"}
    chain = validate_redirect_chain(
        "https://a.example.org/1",
        ["https://b.example.org/2", "https://a.example.org/3", "https://b.example.org/4"],
        allowlist=allow,
        resolver=lambda _h: ["93.184.216.34"],
    )
    assert len(chain) == 4

    with pytest.raises(RedirectLimitError):
        validate_redirect_chain(
            "https://a.example.org/1",
            [
                "https://b.example.org/2",
                "https://a.example.org/3",
                "https://b.example.org/4",
                "https://a.example.org/5",
            ],
            allowlist=allow,
            resolver=lambda _h: ["93.184.216.34"],
        )


async def test_pinned_ssrf_client_follows_safe_redirects_and_pins_ip() -> None:
    seen_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append(request)
        if request.url.path == "/start":
            return httpx.Response(302, headers={"Location": "https://cdn.example.org/final"})
        return httpx.Response(200, content=b"hello story", headers={"Content-Type": "text/plain"})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as raw_client:
        client = PinnedSSRFClient(
            allowlist={"api.example.org", "cdn.example.org"},
            resolver=lambda _h: ["93.184.216.34"],
            client=raw_client,
        )
        res = await client.fetch("https://api.example.org/start")

    assert res.status_code == 200
    assert res.body == b"hello story"
    assert res.pinned_ip == "93.184.216.34"
    assert len(res.redirect_chain) == 2
    # Direct mode connects straight to the pinned IP with TLS SNI & Host set to original hostname.
    assert seen_requests[0].url.host == "93.184.216.34"
    assert seen_requests[0].headers["Host"] == "api.example.org"
    assert seen_requests[0].extensions["sni_hostname"] == b"api.example.org"
    assert seen_requests[1].url.host == "93.184.216.34"
    assert seen_requests[1].headers["Host"] == "cdn.example.org"
    assert seen_requests[1].extensions["sni_hostname"] == b"cdn.example.org"


async def test_pinned_ssrf_client_proxied_mode_preserves_hostname_for_squid() -> None:
    seen_hosts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_hosts.append(request.url.host)
        return httpx.Response(200, content=b"via squid")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as raw_client:
        client = PinnedSSRFClient(
            allowlist={"api.example.org"},
            resolver=lambda _h: ["93.184.216.34"],
            client=raw_client,
            proxy_url="http://10.250.20.2:3128",
        )
        res = await client.fetch("https://api.example.org/feed")

    assert res.body == b"via squid"
    assert seen_hosts == ["api.example.org"]


async def test_pinned_ssrf_client_blocks_redirect_to_metadata_or_unlisted() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "http://169.254.169.254/latest/meta-data/"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as raw_client:
        client = PinnedSSRFClient(
            allowlist={"api.example.org"},
            resolver=lambda _h: ["93.184.216.34"],
            client=raw_client,
        )
        with pytest.raises(SSRFError):
            await client.fetch("https://api.example.org/start")


async def test_pinned_ssrf_client_enforces_streaming_byte_cap() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"A" * 2048)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as raw_client:
        client = PinnedSSRFClient(
            allowlist={"api.example.org"},
            resolver=lambda _h: ["93.184.216.34"],
            client=raw_client,
        )
        with pytest.raises(PayloadTooLargeError):
            await client.fetch("https://api.example.org/huge", max_bytes=1024)
