"""DNS-pinned SSRF guard and allowlist-enforcing HTTP fetcher (VSEC-05, VSEC-21)."""

from __future__ import annotations

import hashlib
import ipaddress
import socket
from collections.abc import Callable, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx

DEFAULT_TEXT_MAX_BYTES = 5 * 1024 * 1024  # 5 MiB
DEFAULT_MEDIA_MAX_BYTES = 50 * 1024 * 1024  # 50 MiB
DEFAULT_TIMEOUT_SECONDS = 20.0
MAX_REDIRECT_HOPS = 3
MAX_URL_LENGTH = 2000

_REDIRECT_STATUS_CODES = frozenset({301, 302, 303, 307, 308})

_BLOCKED_IPV4_NETWORKS = (
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("100.64.0.0/10"),  # Carrier-grade NAT / Tailscale
    ipaddress.ip_network("127.0.0.0/8"),  # Loopback
    ipaddress.ip_network("169.254.0.0/16"),  # Link-local & cloud metadata (169.254.169.254)
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.0.0.0/24"),
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("198.18.0.0/15"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
    ipaddress.ip_network("224.0.0.0/4"),  # Multicast
    ipaddress.ip_network("240.0.0.0/4"),  # Reserved / broadcast
)

_BLOCKED_IPV6_NETWORKS = (
    ipaddress.ip_network("::/128"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),  # Unique local (includes Tailscale fd7a::)
    ipaddress.ip_network("fe80::/10"),  # Link-local
    ipaddress.ip_network("ff00::/8"),  # Multicast
    ipaddress.ip_network("2001:db8::/32"),  # Documentation
)

ResolverFn = Callable[[str], Sequence[str]]


class SSRFError(ValueError):
    """Raised when a URL, DNS record, or network target violates SSRF controls."""


class DomainNotAllowedError(SSRFError):
    """Raised when a hostname is not present in the exact Squid domain allowlist."""


class RedirectLimitError(SSRFError):
    """Raised when an HTTP response exceeds the maximum permitted redirect hops."""


class PayloadTooLargeError(SSRFError):
    """Raised when streamed response bytes exceed the configured byte cap."""


@dataclass(frozen=True)
class PinnedResolution:
    """Validated HTTPS target paired with its DNS-pinned public unicast IP."""

    url: str
    hostname: str
    ip: str
    port: int = 443


@dataclass(frozen=True)
class FetchResult:
    """Result of an SSRF-checked, size-bounded HTTP fetch."""

    final_url: str
    pinned_ip: str
    status_code: int
    content_type: str
    body: bytes
    sha256: str
    redirect_chain: tuple[PinnedResolution, ...]


def is_public_unicast_ip(ip_str: str) -> bool:
    """Return True iff *ip_str* is a globally routable public unicast IPv4/IPv6 address."""
    try:
        addr = ipaddress.ip_address(ip_str)
    except ValueError:
        return False

    if isinstance(addr, ipaddress.IPv6Address):
        # Unwrap IPv4-mapped IPv6 addresses (e.g. ::ffff:127.0.0.1, ::ffff:169.254.169.254).
        if addr.ipv4_mapped is not None:
            return is_public_unicast_ip(str(addr.ipv4_mapped))
        if addr.sixtofour is not None and not is_public_unicast_ip(str(addr.sixtofour)):
            return False
        if any(addr in net for net in _BLOCKED_IPV6_NETWORKS):
            return False
        return addr.is_global

    if any(addr in net for net in _BLOCKED_IPV4_NETWORKS):
        return False
    return addr.is_global


def load_domain_allowlist(path: Path) -> frozenset[str]:
    """Load non-comment domain entries from a Squid dstdomain allowlist file."""
    entries: set[str] = set()
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        entries.add(line.lower())
    return frozenset(entries)


def domain_matches_allowlist(hostname: str, allowlist: AbstractSet[str]) -> bool:
    """Match *hostname* against Squid dstdomain syntax (exact or leading-dot suffix)."""
    host = hostname.strip().rstrip(".").lower()
    if not host or not allowlist:
        return False
    for raw_entry in allowlist:
        entry = raw_entry.strip().lower()
        if not entry:
            continue
        if entry.startswith("."):
            suffix = entry[1:]
            if host == suffix or host.endswith(entry):
                return True
        elif host == entry:
            return True
    return False


def _default_resolver(hostname: str) -> list[str]:
    try:
        infos = socket.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise SSRFError(f"DNS resolution failed for {hostname!r}: {exc}") from exc

    ips: list[str] = []
    for _family, _socktype, _proto, _canonname, sockaddr in infos:
        ip_str = str(sockaddr[0])
        if ip_str not in ips:
            ips.append(ip_str)
    return ips


def _normalize_hostname(raw_host: str) -> str:
    stripped = raw_host.strip().rstrip(".")
    if not stripped:
        raise SSRFError("URL hostname is empty.")
    try:
        ipaddress.ip_address(stripped.strip("[]"))
    except ValueError:
        pass
    else:
        raise SSRFError(f"Raw IP literals are forbidden: {stripped!r}")

    try:
        ascii_host = stripped.encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise SSRFError(f"Invalid IDNA hostname {stripped!r}: {exc}") from exc

    if not ascii_host or ".." in ascii_host or any(ch.isspace() for ch in ascii_host):
        raise SSRFError(f"Malformed hostname: {stripped!r}")
    return ascii_host


def validate_and_pin_url(
    url: str,
    *,
    allowlist: AbstractSet[str] | None = None,
    resolver: ResolverFn | None = None,
    max_url_length: int = MAX_URL_LENGTH,
) -> PinnedResolution:
    """Validate URL syntax, allowlist membership, and DNS records; return a pinned IP."""
    if not url or len(url) > max_url_length:
        raise SSRFError(f"URL empty or exceeds max length ({max_url_length}).")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in url):
        raise SSRFError("URL contains forbidden control characters.")

    parsed = urlsplit(url)
    if parsed.scheme.lower() != "https":
        raise SSRFError(f"Only HTTPS URLs are permitted (got {parsed.scheme!r}).")
    if parsed.username is not None or parsed.password is not None:
        raise SSRFError("URL userinfo credentials are forbidden.")
    if parsed.port not in (None, 443):
        raise SSRFError(f"Only port 443 is permitted (got {parsed.port!r}).")
    if not parsed.hostname:
        raise SSRFError("URL is missing a hostname.")

    hostname = _normalize_hostname(parsed.hostname)
    if allowlist is not None and not domain_matches_allowlist(hostname, allowlist):
        raise DomainNotAllowedError(f"Domain {hostname!r} is not in the egress allowlist.")

    resolve = resolver or _default_resolver
    resolved_ips = list(resolve(hostname))
    if not resolved_ips:
        raise SSRFError(f"DNS resolver returned no IP addresses for {hostname!r}.")

    for ip_str in resolved_ips:
        if not is_public_unicast_ip(ip_str):
            raise SSRFError(f"Hostname {hostname!r} resolved to blocked non-public IP {ip_str!r}.")

    return PinnedResolution(url=url, hostname=hostname, ip=resolved_ips[0], port=443)


def validate_redirect_chain(
    start_url: str,
    hop_urls: Sequence[str],
    *,
    allowlist: AbstractSet[str] | None = None,
    resolver: ResolverFn | None = None,
    max_hops: int = MAX_REDIRECT_HOPS,
) -> list[PinnedResolution]:
    """Validate an initial URL plus every redirect hop (max *max_hops*)."""
    if len(hop_urls) > max_hops:
        raise RedirectLimitError(
            f"Redirect chain has {len(hop_urls)} hops, exceeding max {max_hops}."
        )
    chain = [validate_and_pin_url(start_url, allowlist=allowlist, resolver=resolver)]
    current = start_url
    for hop in hop_urls:
        resolved_next = urljoin(current, hop)
        chain.append(validate_and_pin_url(resolved_next, allowlist=allowlist, resolver=resolver))
        current = resolved_next
    return chain


def _build_pinned_request_url(url: str, pinned: PinnedResolution) -> str:
    """Rewrite an HTTPS URL to connect directly to the validated IP on port 443."""
    parsed = urlsplit(url)
    ip_host = f"[{pinned.ip}]" if ":" in pinned.ip else pinned.ip
    path = parsed.path or "/"
    query = f"?{parsed.query}" if parsed.query else ""
    return f"https://{ip_host}:{pinned.port}{path}{query}"


class PinnedSSRFClient:
    """SSRF-guarded async HTTP client enforcing allowlist, DNS pinning, redirects, and byte caps.

    - When ``proxy_url`` is None (direct mode), connects strictly to ``https://<pinned.ip>:443/...``
      with ``Host: <hostname>`` and TLS ``sni_hostname`` set to ``<hostname>`` to close the
      TOCTOU DNS-rebinding window completely.
    - When ``proxy_url`` is configured (e.g. ``http://10.250.20.2:3128``), preserves the validated
      hostname URL so Squid's ``dstdomain`` allowlist and ``blocked_dst`` CIDR ACLs both enforce.
    """

    def __init__(
        self,
        *,
        allowlist: AbstractSet[str],
        resolver: ResolverFn | None = None,
        client: httpx.AsyncClient | None = None,
        proxy_url: str | None = None,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        max_redirects: int = MAX_REDIRECT_HOPS,
    ) -> None:
        self.allowlist = frozenset(d.lower() for d in allowlist)
        self.resolver = resolver
        self._external_client = client
        self.proxy_url = proxy_url
        self.timeout_seconds = timeout_seconds
        self.max_redirects = max_redirects

    async def fetch(
        self,
        url: str,
        *,
        max_bytes: int = DEFAULT_TEXT_MAX_BYTES,
        headers: dict[str, str] | None = None,
    ) -> FetchResult:
        """Fetch *url* with per-hop allowlist + DNS validation and streaming byte cap."""
        if max_bytes <= 0:
            raise ValueError("max_bytes must be positive.")

        current_url = url
        chain: list[PinnedResolution] = []

        owns_client = self._external_client is None
        client = self._external_client or httpx.AsyncClient(
            proxy=self.proxy_url,
            follow_redirects=False,
            timeout=self.timeout_seconds,
        )

        try:
            for hop_index in range(self.max_redirects + 1):
                pinned = validate_and_pin_url(
                    current_url,
                    allowlist=self.allowlist,
                    resolver=self.resolver,
                )
                chain.append(pinned)

                request_headers = dict(headers or {})
                request_headers["Host"] = pinned.hostname

                if self.proxy_url is None:
                    wire_url = _build_pinned_request_url(current_url, pinned)
                    extensions: dict[str, object] = {
                        "sni_hostname": pinned.hostname.encode("ascii")
                    }
                else:
                    wire_url = current_url
                    extensions = {}

                async with client.stream(
                    "GET",
                    wire_url,
                    headers=request_headers,
                    extensions=extensions,
                    follow_redirects=False,
                    timeout=self.timeout_seconds,
                ) as response:
                    if response.status_code in _REDIRECT_STATUS_CODES:
                        location = response.headers.get("location")
                        if not location:
                            raise SSRFError("Redirect response missing Location header.")
                        if hop_index >= self.max_redirects:
                            raise RedirectLimitError(
                                f"Exceeded maximum redirect hops ({self.max_redirects})."
                            )
                        current_url = urljoin(current_url, location)
                        continue

                    declared_len = response.headers.get("content-length")
                    if declared_len is not None:
                        try:
                            if int(declared_len) > max_bytes:
                                raise PayloadTooLargeError(
                                    f"Content-Length {declared_len} exceeds cap {max_bytes}."
                                )
                        except ValueError:
                            pass

                    buf = bytearray()
                    digest = hashlib.sha256()
                    async for chunk in response.aiter_bytes():
                        if len(buf) + len(chunk) > max_bytes:
                            raise PayloadTooLargeError(
                                f"Streamed response exceeded max_bytes cap ({max_bytes})."
                            )
                        buf.extend(chunk)
                        digest.update(chunk)

                    content_type = response.headers.get("content-type", "").split(";", 1)[0].strip()
                    return FetchResult(
                        final_url=current_url,
                        pinned_ip=pinned.ip,
                        status_code=response.status_code,
                        content_type=content_type.lower(),
                        body=bytes(buf),
                        sha256=digest.hexdigest(),
                        redirect_chain=tuple(chain),
                    )
        finally:
            if owns_client:
                await client.aclose()

        raise RedirectLimitError(f"Exceeded maximum redirect hops ({self.max_redirects}).")
