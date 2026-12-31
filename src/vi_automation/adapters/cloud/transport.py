"""Fail-closed VSEC-28 cloud gate and Squid-pinned transport protocol for `vi-cloud-ai`."""

from __future__ import annotations

import os
from typing import Any, Protocol
from urllib.parse import urlsplit

from vi_automation.adapters.router import CloudAIDisabledError

ALLOWED_CLOUD_AI_HOSTS: frozenset[str] = frozenset(
    {
        "generativelanguage.googleapis.com",
        "api.higgsfield.ai",
        "api.elevenlabs.io",
        "api.klingai.com",
        "api.tripo3d.ai",
    }
)


class CloudJsonTransport(Protocol):
    """Async JSON/bytes transport routed strictly via `vi-squid` (`10.250.20.14` -> `.2`)."""

    async def post_json(
        self,
        url: str,
        *,
        headers: dict[str, str],
        payload: dict[str, Any],
    ) -> dict[str, Any]: ...


def require_cloud_ai_enabled(allow_cloud_ai: bool | None = None) -> None:
    """Enforce VSEC-28 fail-closed default (`VI_ALLOW_CLOUD_AI=false`)."""
    if allow_cloud_ai is None:
        env_enabled = os.environ.get("VI_ALLOW_CLOUD_AI", "false").strip().lower() == "true"
    else:
        env_enabled = bool(allow_cloud_ai)

    if not env_enabled:
        raise CloudAIDisabledError(
            "VSEC-28: Tier 2 cloud AI adapter refused execution because VI_ALLOW_CLOUD_AI is false."
        )


def assert_allowed_cloud_url(url: str) -> None:
    """Verify cloud endpoint uses HTTPS on an exact `allow_cloud_ai.txt` hostname."""
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme.lower() != "https" or host not in ALLOWED_CLOUD_AI_HOSTS:
        raise PermissionError(f"VSEC-05: Cloud AI request to unapproved host rejected: {url!r}")
