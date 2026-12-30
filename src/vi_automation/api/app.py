"""Model-free FastAPI backend (`vi-api`) enforcing constant-time X-Service-Token (Phase 7)."""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from vi_automation.publisher.outbox import sign_confirmation_ticket
from vi_automation.schemas.analytics import EpisodeMetricsSnapshot, TemplatePerformanceScore
from vi_automation.schemas.profile import ChannelProfile, load_channel_profile
from vi_automation.schemas.publish import (
    ConfirmationTicket,
    OAuthTokenStatus,
    Platform,
    PublishOutboxEntry,
    PublishStatus,
)

MAX_MAC_UPLOAD_BYTES = 50 * 1024 * 1024  # 50 MiB cap (VSEC-21 / VSEC-36)
_SAFE_FILENAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_SHA256_HEX_RE = re.compile(r"^[0-9a-fA-F]{64}$")


def _read_secret_value(env_key: str, file_env_key: str, default_path: str) -> str | None:
    inline = os.environ.get(env_key, "").strip()
    if inline:
        return inline
    secret_path = Path(os.environ.get(file_env_key, default_path))
    try:
        if not secret_path.exists() or secret_path.is_symlink() or not secret_path.is_file():
            return None
        st = secret_path.stat()
        if (st.st_mode & 0o077) != 0:
            return None
        val = secret_path.read_text(encoding="utf-8").strip()
        return val or None
    except OSError:
        return None


def _constant_time_token_match(provided: str | None, expected: str | None) -> bool:
    if not provided or not expected:
        return False
    digest_a = hashlib.sha256(provided.encode("utf-8")).digest()
    digest_b = hashlib.sha256(expected.encode("utf-8")).digest()
    return hmac.compare_digest(digest_a, digest_b) and len(provided) == len(expected)


class EpisodeRegistrationRequest(BaseModel):
    """Metadata payload registering an episode draft in `vi-api`."""

    model_config = ConfigDict(extra="forbid")

    episode_id: str = Field(min_length=3, max_length=128, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    channel_profile_id: str = Field(min_length=2, max_length=64)
    title: str = Field(min_length=3, max_length=256)
    platform: Platform = Platform.YOUTUBE_SHORT
    artifact_sha256: str = Field(min_length=64, max_length=64)
    contains_synthetic_media: bool = False


class TicketMintRequest(BaseModel):
    """Step-1 single-use confirmation ticket mint payload (VSEC-35)."""

    model_config = ConfigDict(extra="forbid")

    episode_id: str = Field(min_length=3, max_length=128, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    artifact_sha256: str = Field(min_length=64, max_length=64)
    platform: Platform = Platform.YOUTUBE_SHORT
    action: Literal["approve_draft", "approve_scheduled", "reject"] = "approve_draft"


class TicketRedeemRequest(BaseModel):
    """Step-2 single-use confirmation ticket redemption payload (VSEC-35, VSEC-38)."""

    model_config = ConfigDict(extra="forbid")

    ticket_id: str = Field(min_length=8, max_length=128, pattern=r"^tkt_[0-9a-f]+$")
    episode_id: str = Field(min_length=3, max_length=128, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    artifact_sha256: str = Field(min_length=64, max_length=64)
    action: Literal["approve_draft", "approve_scheduled", "reject"] = "approve_draft"


@dataclass(slots=True)
class ApiState:
    """In-memory / repository-backed state container for `vi-api`."""

    web_service_token: str | None = None
    mac_service_token: str | None = None
    ticket_signing_secret: str = field(default_factory=lambda: secrets.token_hex(32))
    allow_cloud_ai: bool = False
    profiles_dir: Path = Path("config/profiles")
    mac_uploads_dir: Path = Path("data/mac-uploads")
    episodes: dict[str, PublishOutboxEntry] = field(default_factory=dict)
    tickets: dict[str, ConfirmationTicket] = field(default_factory=dict)
    ticket_actions: dict[str, str] = field(default_factory=dict)
    analytics_snapshots: list[EpisodeMetricsSnapshot] = field(default_factory=list)
    template_scores: list[TemplatePerformanceScore] = field(default_factory=list)
    oauth_statuses: list[OAuthTokenStatus] = field(default_factory=list)


def create_api_app(state: ApiState | None = None) -> FastAPI:
    """Construct the model-free FastAPI backend (`vi-api`)."""
    api_state = state or ApiState(
        web_service_token=_read_secret_value(
            "VI_WEB_TOKEN", "VI_WEB_TOKEN_FILE", "/run/secrets/vi_web_token"
        ),
        mac_service_token=_read_secret_value(
            "VI_MAC_API_TOKEN", "VI_MAC_API_TOKEN_FILE", "/run/secrets/vi_mac_api_token"
        ),
        allow_cloud_ai=os.environ.get("VI_ALLOW_CLOUD_AI", "false").strip().lower() == "true",
    )

    app = FastAPI(
        title="V&I Automation Internal API (vi-api)",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    def require_bff_token(
        x_service_token: str | None = Header(default=None, alias="X-Service-Token"),
    ) -> None:
        expected_web = api_state.web_service_token
        expected_mac = api_state.mac_service_token
        if not expected_web and not expected_mac:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Internal service tokens not configured on vi-api (VSEC-10).",
            )
        valid_web = _constant_time_token_match(x_service_token, expected_web)
        valid_mac = _constant_time_token_match(x_service_token, expected_mac)
        if not (valid_web or valid_mac):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or missing X-Service-Token (VSEC-24).",
            )

    @app.get("/health")
    @app.get("/healthz")
    async def health() -> dict[str, object]:
        return {
            "status": "ok",
            "service": "vi-api",
            "model_free": True,
            "allow_cloud_ai": api_state.allow_cloud_ai,
        }

    @app.get("/v1/overview", dependencies=[Depends(require_bff_token)])
    @app.get("/api/v1/overview", dependencies=[Depends(require_bff_token)])
    async def get_overview() -> dict[str, object]:
        return {
            "tier": "pro_monetized" if api_state.allow_cloud_ai else "free_local",
            "allow_cloud_ai": api_state.allow_cloud_ai,
            "tailscale_funnel_enabled": False,
            "queued_episodes": len(api_state.episodes),
            "episodes": [ep.model_dump(mode="json") for ep in api_state.episodes.values()],
        }

    @app.get("/v1/episodes", dependencies=[Depends(require_bff_token)])
    @app.get("/api/v1/episodes", dependencies=[Depends(require_bff_token)])
    async def list_episodes() -> dict[str, object]:
        return {"episodes": [ep.model_dump(mode="json") for ep in api_state.episodes.values()]}

    @app.post(
        "/v1/episodes",
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_bff_token)],
    )
    @app.post(
        "/api/v1/episodes",
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_bff_token)],
    )
    async def register_episode(body: EpisodeRegistrationRequest) -> dict[str, object]:
        if not _SHA256_HEX_RE.match(body.artifact_sha256):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="artifact_sha256 must be 64 hexadecimal characters.",
            )
        now = datetime.now(UTC)
        entry = PublishOutboxEntry(
            outbox_id=f"outbox-{body.episode_id}",
            episode_id=body.episode_id,
            platform=body.platform,
            artifact_path=f"data/approved-exports/{body.episode_id}.mp4",
            artifact_sha256=body.artifact_sha256.lower(),
            status=PublishStatus.AWAITING_APPROVAL,
            contains_synthetic_media=body.contains_synthetic_media,
            title=body.title,
            created_at=now,
            updated_at=now,
        )
        api_state.episodes[body.episode_id] = entry
        return entry.model_dump(mode="json")

    @app.get("/v1/profiles", dependencies=[Depends(require_bff_token)])
    @app.get("/api/v1/profiles", dependencies=[Depends(require_bff_token)])
    async def list_profiles() -> dict[str, object]:
        loaded: list[ChannelProfile] = []
        if api_state.profiles_dir.exists():
            for yaml_path in sorted(api_state.profiles_dir.glob("*.yaml")):
                loaded.append(load_channel_profile(yaml_path))
        return {"profiles": [p.model_dump(mode="json") for p in loaded]}

    @app.post(
        "/v1/tickets/mint",
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_bff_token)],
    )
    @app.post(
        "/api/v1/tickets/mint",
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_bff_token)],
    )
    async def mint_ticket(
        payload: TicketMintRequest,
        x_verified_owner: str | None = Header(default=None, alias="X-Verified-Owner"),
    ) -> dict[str, object]:
        owner = (x_verified_owner or "").strip().lower()
        if not owner:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing X-Verified-Owner header for ticket minting (VSEC-35).",
            )
        if not _SHA256_HEX_RE.match(payload.artifact_sha256):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="artifact_sha256 must be 64 hexadecimal characters.",
            )

        existing = api_state.episodes.get(payload.episode_id)
        if existing is not None and not hmac.compare_digest(
            existing.artifact_sha256, payload.artifact_sha256.lower()
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="VSEC-38 SHA-256 tamper mismatch against outbox episode.",
            )

        now = datetime.now(UTC)
        expires_at = now + timedelta(minutes=10)
        ticket_id = f"tkt_{secrets.token_hex(16)}"
        privacy: Literal["private", "scheduled"] = (
            "scheduled" if payload.action == "approve_scheduled" else "private"
        )
        sig = sign_confirmation_ticket(
            signing_secret=api_state.ticket_signing_secret,
            ticket_id=ticket_id,
            episode_id=payload.episode_id,
            platform=payload.platform,
            artifact_sha256=payload.artifact_sha256.lower(),
            privacy_status=privacy,
            approved_by=owner,
            expires_at=expires_at,
        )
        ticket = ConfirmationTicket(
            ticket_id=ticket_id,
            episode_id=payload.episode_id,
            platform=payload.platform,
            artifact_sha256=payload.artifact_sha256.lower(),
            privacy_status=privacy,
            approved_by=owner,
            created_at=now,
            expires_at=expires_at,
            consumed=False,
            signature=sig,
        )
        api_state.tickets[ticket_id] = ticket
        api_state.ticket_actions[ticket_id] = payload.action
        return {
            "ticket_id": ticket.ticket_id,
            "episode_id": ticket.episode_id,
            "artifact_sha256": ticket.artifact_sha256,
            "action": payload.action,
            "expires_at": ticket.expires_at.isoformat(),
            "signature": ticket.signature,
            "single_use": True,
        }

    @app.post("/v1/tickets/redeem", dependencies=[Depends(require_bff_token)])
    @app.post("/api/v1/tickets/redeem", dependencies=[Depends(require_bff_token)])
    async def redeem_ticket(
        payload: TicketRedeemRequest,
        x_verified_owner: str | None = Header(default=None, alias="X-Verified-Owner"),
    ) -> dict[str, object]:
        owner = (x_verified_owner or "").strip().lower()
        if not owner:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing X-Verified-Owner header for ticket redemption (VSEC-35).",
            )

        ticket = api_state.tickets.get(payload.ticket_id)
        if ticket is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="VSEC-35: Confirmation ticket not found.",
            )
        if ticket.consumed:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="VSEC-35: Single-use confirmation ticket already consumed.",
            )
        now = datetime.now(UTC)
        if now >= ticket.expires_at.astimezone(UTC):
            raise HTTPException(
                status_code=status.HTTP_410_GONE,
                detail="VSEC-35: Confirmation ticket expired.",
            )
        if ticket.approved_by.strip().lower() != owner:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="VSEC-35: Ticket owner mismatch.",
            )
        if (
            ticket.episode_id != payload.episode_id
            or api_state.ticket_actions.get(payload.ticket_id) != payload.action
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="VSEC-35: Ticket episode or action binding mismatch.",
            )
        if not hmac.compare_digest(ticket.artifact_sha256, payload.artifact_sha256.lower()):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="VSEC-38 CRITICAL: Artifact SHA-256 mismatch at ticket redemption.",
            )

        api_state.tickets[payload.ticket_id] = ticket.model_copy(
            update={"consumed": True, "consumed_at": now}
        )
        new_status = (
            PublishStatus.REJECTED if payload.action == "reject" else PublishStatus.APPROVED
        )
        existing = api_state.episodes.get(payload.episode_id)
        if existing is not None:
            api_state.episodes[payload.episode_id] = existing.model_copy(
                update={
                    "status": new_status,
                    "ticket_id": ticket.ticket_id,
                    "updated_at": now,
                }
            )

        return {
            "receipt_id": f"rcpt_{secrets.token_hex(10)}",
            "ticket_id": ticket.ticket_id,
            "episode_id": ticket.episode_id,
            "status": new_status.value,
            "consumed_at": now.isoformat(),
        }

    @app.get("/v1/analytics", dependencies=[Depends(require_bff_token)])
    @app.get("/api/v1/analytics", dependencies=[Depends(require_bff_token)])
    async def get_analytics() -> dict[str, object]:
        return {
            "snapshots": [s.model_dump(mode="json") for s in api_state.analytics_snapshots],
            "template_scores": [t.model_dump(mode="json") for t in api_state.template_scores],
        }

    @app.get("/v1/security", dependencies=[Depends(require_bff_token)])
    @app.get("/api/v1/security", dependencies=[Depends(require_bff_token)])
    async def get_security_posture() -> dict[str, object]:
        return {
            "allow_cloud_ai": api_state.allow_cloud_ai,
            "tailscale_funnel_enabled": False,
            "squid_proxy": "10.250.20.2:3128",
            "no_network_sandboxes": ["vi-intake-parser", "vi-clamav", "vi-renderer"],
            "oauth_tokens": [o.model_dump(mode="json") for o in api_state.oauth_statuses],
        }

    @app.api_route(
        "/v1/mac/publish",
        methods=["GET", "POST", "PUT", "DELETE"],
        dependencies=[Depends(require_bff_token)],
    )
    @app.api_route(
        "/v1/mac/publish/{subpath:path}",
        methods=["GET", "POST", "PUT", "DELETE"],
        dependencies=[Depends(require_bff_token)],
    )
    @app.api_route(
        "/api/mac/publish",
        methods=["GET", "POST", "PUT", "DELETE"],
        dependencies=[Depends(require_bff_token)],
    )
    @app.api_route(
        "/api/mac/publish/{subpath:path}",
        methods=["GET", "POST", "PUT", "DELETE"],
        dependencies=[Depends(require_bff_token)],
    )
    async def forbid_mac_publish_bypass(subpath: str = "") -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={
                "error": "publish_bypass_forbidden",
                "detail": (
                    "VSEC-35: MacBook Air M4 API cannot trigger direct publishing or "
                    "bypass single-use owner confirmation tickets."
                ),
            },
        )

    @app.post(
        "/v1/mac/uploads",
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_bff_token)],
    )
    @app.post(
        "/api/mac/uploads",
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_bff_token)],
    )
    async def stream_mac_upload(
        request: Request,
        x_upload_filename: str = Header(..., alias="X-Upload-Filename"),
    ) -> dict[str, object]:
        """Stream binary upload from Mac to `data/mac-uploads/` for `vi-intake-parser` handoff.

        Never parses, decodes, or executes uploaded bytes inside `vi-api` (`VSEC-36`).
        """
        raw_name = x_upload_filename.strip()
        if not _SAFE_FILENAME_RE.match(raw_name) or ".." in raw_name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or unsafe X-Upload-Filename.",
            )

        api_state.mac_uploads_dir.mkdir(parents=True, exist_ok=True)
        staged_name = f"{secrets.token_hex(8)}_{raw_name}"
        dest_path = api_state.mac_uploads_dir / staged_name

        open_flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        if hasattr(os, "O_NOFOLLOW"):
            open_flags |= os.O_NOFOLLOW

        fd = os.open(dest_path, open_flags, 0o600)
        digest = hashlib.sha256()
        total_bytes = 0
        try:
            with os.fdopen(fd, "wb") as handle:
                async for chunk in request.stream():
                    if not chunk:
                        continue
                    total_bytes += len(chunk)
                    if total_bytes > MAX_MAC_UPLOAD_BYTES:
                        raise HTTPException(
                            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            detail="Mac upload exceeds 50 MiB Intake Gateway cap (VSEC-36).",
                        )
                    handle.write(chunk)
                    digest.update(chunk)
        except Exception:
            dest_path.unlink(missing_ok=True)
            raise

        if total_bytes == 0:
            dest_path.unlink(missing_ok=True)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Empty upload payload rejected.",
            )

        return {
            "upload_id": staged_name,
            "staged_path": str(dest_path),
            "byte_size": total_bytes,
            "sha256": digest.hexdigest(),
            "intake_status": "queued_for_vi_intake_parser",
        }

    return app
