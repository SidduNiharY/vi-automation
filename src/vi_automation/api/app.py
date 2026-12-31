"""Model-free FastAPI backend (`vi-api`) enforcing constant-time X-Service-Token (Phase 7 & 10A)."""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from vi_automation.db.models import (
    GenerationJob,
    HumanPreference,
    LoreEntry,
    StoryCluster,
)
from vi_automation.db.session import build_database_url_from_env, create_sync_engine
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
_MEDIA_STREAM_CHUNK_BYTES = 256 * 1024  # 256 KiB chunked Range streaming (U20)
_SAFE_FILENAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_EPISODE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{2,127}$")
_SHA256_HEX_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_SINGLE_RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")

# Strict U20 media variant allowlist -> (candidate relative filenames, media_type)
_MEDIA_VARIANT_FILES: dict[str, tuple[tuple[str, ...], str]] = {
    "short_9x16_proxy": (("short_9x16_proxy.mp4", "short_9x16.mp4", "short.mp4"), "video/mp4"),
    "long_16x9_proxy": (("long_16x9_proxy.mp4", "long_16x9.mp4", "long.mp4"), "video/mp4"),
    "short_9x16_master": (("short_9x16_master.mp4", "master_9x16.mp4"), "video/mp4"),
    "review_beats": (("review-beats.jpg", "review_beats.jpg", "review-beats.png"), "image/jpeg"),
    "review_phone": (("review-phone.jpg", "review_phone.jpg", "review-phone.png"), "image/jpeg"),
}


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


def _validate_https_urls(urls: list[str]) -> list[str]:
    """Validate syntax of submitted source URLs without fetching them (VSEC-06/VSEC-21)."""
    validated: list[str] = []
    for raw in urls:
        candidate = raw.strip()
        if not candidate:
            continue
        parsed = urlsplit(candidate)
        if parsed.scheme.lower() != "https" or not parsed.hostname:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=(
                    f"Only well-formed HTTPS URLs are accepted for intake queueing: {candidate!r}"
                ),
            )
        validated.append(candidate)
    return validated


def _parse_single_byte_range(range_header: str, file_size: int) -> tuple[int, int]:
    """Parse an RFC 9110 single byte range (`bytes=start-end`, `bytes=start-`, `bytes=-suffix`)."""
    cleaned = range_header.strip()
    if "," in cleaned:
        raise HTTPException(
            status_code=status.HTTP_416_RANGE_NOT_SATISFIABLE,
            detail="Multi-range requests are not supported.",
            headers={"Content-Range": f"bytes */{file_size}"},
        )
    match = _SINGLE_RANGE_RE.match(cleaned)
    if not match or file_size <= 0:
        raise HTTPException(
            status_code=status.HTTP_416_RANGE_NOT_SATISFIABLE,
            detail="Invalid Range header.",
            headers={"Content-Range": f"bytes */{file_size}"},
        )

    start_raw, end_raw = match.group(1), match.group(2)
    if not start_raw and not end_raw:
        raise HTTPException(
            status_code=status.HTTP_416_RANGE_NOT_SATISFIABLE,
            detail="Empty Range bounds.",
            headers={"Content-Range": f"bytes */{file_size}"},
        )

    if not start_raw:
        suffix_len = int(end_raw)
        if suffix_len <= 0:
            raise HTTPException(
                status_code=status.HTTP_416_RANGE_NOT_SATISFIABLE,
                detail="Zero-length suffix range.",
                headers={"Content-Range": f"bytes */{file_size}"},
            )
        start = max(0, file_size - suffix_len)
        end = file_size - 1
    else:
        start = int(start_raw)
        end = int(end_raw) if end_raw else file_size - 1
        if start >= file_size or end < start:
            raise HTTPException(
                status_code=status.HTTP_416_RANGE_NOT_SATISFIABLE,
                detail="Requested byte range out of bounds.",
                headers={"Content-Range": f"bytes */{file_size}"},
            )
        end = min(end, file_size - 1)

    return start, end


def _resolve_confined_media_path(
    review_out_dir: Path, episode_id: str, variant: str
) -> tuple[Path, str]:
    """Confine media path strictly inside `review_out_dir` with `O_NOFOLLOW` symlink checks."""
    if not _EPISODE_ID_RE.match(episode_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid episode_id format rejected (VSEC-24).",
        )
    variant_spec = _MEDIA_VARIANT_FILES.get(variant)
    if variant_spec is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unapproved media variant rejected (U20).",
        )

    filenames, media_type = variant_spec
    root_resolved = review_out_dir.resolve()
    episode_dir = review_out_dir / episode_id

    if episode_dir.is_symlink():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Symlink escape rejected in review-out directory.",
        )

    for candidate_name in filenames:
        candidate = episode_dir / candidate_name
        if candidate.is_symlink():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Symlink media artifact rejected (O_NOFOLLOW).",
            )
        if candidate.exists() and candidate.is_file():
            resolved = candidate.resolve()
            if not resolved.is_relative_to(root_resolved):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Path traversal outside review_out_dir rejected.",
                )
            mime = "image/png" if candidate.suffix.lower() == ".png" else media_type
            return candidate, mime

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Media artifact not found for {episode_id}/{variant}.",
    )


def _stream_file_slice(path: Path, *, start: int, length: int) -> Iterator[bytes]:
    """Stream exact byte slice using O_NOFOLLOW in bounded 256 KiB chunks."""
    open_flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        open_flags |= os.O_NOFOLLOW
    fd = os.open(path, open_flags)
    remaining = length
    with os.fdopen(fd, "rb") as handle:
        if start > 0:
            handle.seek(start)
        while remaining > 0:
            chunk = handle.read(min(_MEDIA_STREAM_CHUNK_BYTES, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


def _build_default_hook_candidates(title: str) -> list[dict[str, Any]]:
    return [
        {
            "index": 0,
            "archetype": "contrarian_stat",
            "hook_text": f"Most automation stacks break on {title} — here is the 60fps local fix.",
            "judge_score": 9.1,
            "rationale": "Strong immediate stakes and concrete payoff within 1.5s.",
        },
        {
            "index": 1,
            "archetype": "mystery_reveal",
            "hook_text": (
                f"One overlooked boundary inside {title} decides whether it scales or crashes."
            ),
            "judge_score": 8.7,
            "rationale": "Curiosity gap designed for vertical retention hold.",
        },
        {
            "index": 2,
            "archetype": "before_after_benchmark",
            "hook_text": (
                f"Before this change, {title} stalled. Watch the exact mechanism that fixed it."
            ),
            "judge_score": 8.4,
            "rationale": "Clear before/after framing for Archify morph clips.",
        },
        {
            "index": 3,
            "archetype": "direct_challenge",
            "hook_text": f"Stop treating {title} like a slideshow — isolate every layer properly.",
            "judge_score": 8.2,
            "rationale": "Direct imperative opener with fast cadence.",
        },
        {
            "index": 4,
            "archetype": "visual_paradox",
            "hook_text": f"How does a 6 GB laptop GPU beat bloated cloud pipelines on {title}?",
            "judge_score": 8.6,
            "rationale": "Hardware contrast drives high saves and rewatches.",
        },
    ]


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


class CustomConceptRequest(BaseModel):
    """Custom concept/URL submission queued for `vi-fetcher` -> `vi-intake-parser` (VSEC-06)."""

    model_config = ConfigDict(extra="forbid")

    channel_profile_id: str = Field(min_length=2, max_length=64)
    title: str = Field(min_length=4, max_length=256)
    notes: str = Field(default="", max_length=4000)
    source_urls: list[str] = Field(default_factory=list, max_length=10)


class PreviewHooksRequest(BaseModel):
    """Step-3 Concept Studio request to generate Best-of-5 hook candidates."""

    model_config = ConfigDict(extra="forbid")

    channel_profile_id: str = Field(min_length=2, max_length=64)
    source_kind: Literal["cluster", "techradar_vault", "lore_bible", "custom_prompt"] = "cluster"
    concept_title: str = Field(min_length=3, max_length=512)
    recipe: dict[str, Any] = Field(default_factory=dict)


class GenerateJobRequest(BaseModel):
    """Concept Studio request queueing a persistent `GenerationJob` for `vi-worker`."""

    model_config = ConfigDict(extra="forbid")

    channel_profile_id: str = Field(min_length=2, max_length=64)
    source_kind: Literal["cluster", "techradar_vault", "lore_bible", "custom_prompt"] = "cluster"
    concept_title: str = Field(min_length=3, max_length=512)
    concept_payload: dict[str, Any] = Field(default_factory=dict)
    recipe: dict[str, Any] = Field(default_factory=dict)
    hook_candidates: list[dict[str, Any]] = Field(default_factory=list)
    selected_hook_idx: int | None = Field(default=None, ge=0, le=9)
    owner_overrides: dict[str, Any] = Field(default_factory=dict)


class ReviewFeedbackRequest(BaseModel):
    """Owner RL feedback (rating/thumbs + tags OR pairwise A/B winner) into `human_preferences`."""

    model_config = ConfigDict(extra="forbid")

    episode_id: str = Field(min_length=3, max_length=128, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    channel_profile_id: str = Field(min_length=2, max_length=64)
    comparison_kind: Literal["single_rating", "pairwise_ab", "hook_pick"] = "single_rating"
    rating_1_to_5: int | None = Field(default=None, ge=1, le=5)
    thumbs: Literal["up", "down"] | None = None
    reason_tags: list[str] = Field(default_factory=list, max_length=12)
    reason_text: str | None = Field(default=None, max_length=1000)
    chosen_ref: str | None = Field(default=None, max_length=256)
    rejected_ref: str | None = Field(default=None, max_length=256)


class StudioAbWinnerRequest(BaseModel):
    """Manual YouTube Studio Test & Compare thumbnail A/B winner capture (U22)."""

    model_config = ConfigDict(extra="forbid")

    episode_id: str = Field(min_length=3, max_length=128, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    channel_profile_id: str = Field(default="tech_ai_explainers", min_length=2, max_length=64)
    winner_variant: str = Field(min_length=2, max_length=64)
    loser_variant: str = Field(min_length=2, max_length=64)
    watch_time_share_pct: float = Field(default=55.0, ge=0.0, le=100.0)


@dataclass(slots=True)
class ApiState:
    """In-memory / optional SQLAlchemy session-backed state container for `vi-api`."""

    web_service_token: str | None = None
    mac_service_token: str | None = None
    ticket_signing_secret: str = field(default_factory=lambda: secrets.token_hex(32))
    allow_cloud_ai: bool = False
    profiles_dir: Path = Path("config/profiles")
    mac_uploads_dir: Path = Path("data/mac-uploads")
    review_out_dir: Path = Path("data/review-out")
    session_factory: Callable[[], Session] | None = None
    episodes: dict[str, PublishOutboxEntry] = field(default_factory=dict)
    tickets: dict[str, ConfirmationTicket] = field(default_factory=dict)
    ticket_actions: dict[str, str] = field(default_factory=dict)
    analytics_snapshots: list[EpisodeMetricsSnapshot] = field(default_factory=list)
    template_scores: list[TemplatePerformanceScore] = field(default_factory=list)
    oauth_statuses: list[OAuthTokenStatus] = field(default_factory=list)
    concepts: list[dict[str, Any]] = field(default_factory=list)
    jobs: dict[str, dict[str, Any]] = field(default_factory=dict)
    human_preferences: list[dict[str, Any]] = field(default_factory=list)


def _auto_session_factory_from_env() -> Callable[[], Session] | None:
    db_url = build_database_url_from_env()
    if not db_url:
        return None
    try:
        engine = create_sync_engine(db_url)
        return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    except Exception:
        return None


def _serialize_job_row(row: GenerationJob) -> dict[str, Any]:
    return {
        "job_id": row.job_id,
        "episode_id": row.episode_id,
        "channel_profile_id": row.channel_profile_id,
        "source_kind": row.source_kind,
        "concept_title": row.concept_title,
        "concept_payload": row.concept_payload_json,
        "recipe": row.recipe_json,
        "status": row.status,
        "current_stage": row.current_stage,
        "hook_candidates": row.hook_candidates_json,
        "selected_hook_idx": row.selected_hook_idx,
        "owner_overrides": row.owner_overrides_json,
        "error_detail": row.error_detail,
        "created_by": row.created_by,
        "created_at": row.created_at.isoformat(),
        "started_at": row.started_at.isoformat() if row.started_at else None,
        "completed_at": row.completed_at.isoformat() if row.completed_at else None,
    }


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
        review_out_dir=Path(os.environ.get("VI_REVIEW_OUT_DIR", "data/review-out")),
        session_factory=_auto_session_factory_from_env(),
    )

    app = FastAPI(
        title="V&I Automation Internal API (vi-api)",
        version="0.2.0",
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
            "db_backed": api_state.session_factory is not None,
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

    # --- Phase 10A Concept Studio & Persistent Generation Jobs ---

    @app.get("/v1/concepts", dependencies=[Depends(require_bff_token)])
    @app.get("/api/v1/concepts", dependencies=[Depends(require_bff_token)])
    async def list_concepts() -> dict[str, object]:
        items: list[dict[str, Any]] = []
        if api_state.session_factory is not None:
            with api_state.session_factory() as session:
                clusters = session.scalars(
                    select(StoryCluster).order_by(StoryCluster.updated_at.desc()).limit(25)
                ).all()
                for cluster in clusters:
                    items.append(
                        {
                            "concept_id": cluster.cluster_key,
                            "source_kind": "cluster",
                            "channel_profile_id": cluster.channel_profile_id,
                            "title": cluster.canonical_title,
                            "summary": cluster.summary,
                            "source_count": cluster.distinct_domain_count,
                            "status": cluster.status,
                        }
                    )
                lore_rows = session.scalars(
                    select(LoreEntry)
                    .where(LoreEntry.is_canon.is_(True))
                    .order_by(LoreEntry.updated_at.desc())
                    .limit(15)
                ).all()
                for lore in lore_rows:
                    items.append(
                        {
                            "concept_id": lore.entry_key,
                            "source_kind": "lore_bible",
                            "channel_profile_id": "scifi_original_shorts",
                            "title": lore.name,
                            "summary": lore.summary,
                            "source_count": 1,
                            "status": lore.status,
                        }
                    )
        items.extend(api_state.concepts)
        return {"concepts": items}

    @app.post(
        "/v1/concepts/custom",
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_bff_token)],
    )
    @app.post(
        "/api/v1/concepts/custom",
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_bff_token)],
    )
    async def submit_custom_concept(
        payload: CustomConceptRequest,
        x_verified_owner: str | None = Header(default="owner", alias="X-Verified-Owner"),
    ) -> dict[str, object]:
        """Validate custom concept/URLs and enqueue a `custom_intake` job without fetching URLs."""
        validated_urls = _validate_https_urls(payload.source_urls)
        now = datetime.now(UTC)
        concept_id = f"custom_{secrets.token_hex(8)}"
        job_id = f"job_{secrets.token_hex(8)}"
        owner = (x_verified_owner or "owner").strip().lower()

        concept_record: dict[str, Any] = {
            "concept_id": concept_id,
            "job_id": job_id,
            "source_kind": "custom_prompt",
            "channel_profile_id": payload.channel_profile_id,
            "title": payload.title.strip(),
            "summary": payload.notes.strip(),
            "source_urls": validated_urls,
            "intake_status": "queued_for_vi_fetcher",
            "created_at": now.isoformat(),
        }
        api_state.concepts.insert(0, concept_record)

        job_payload: dict[str, Any] = {
            "job_id": job_id,
            "episode_id": None,
            "channel_profile_id": payload.channel_profile_id,
            "source_kind": "custom_prompt",
            "concept_title": payload.title.strip(),
            "concept_payload": {
                "concept_id": concept_id,
                "notes": payload.notes.strip(),
                "source_urls": validated_urls,
            },
            "recipe": {"mode": "custom_intake"},
            "status": "queued",
            "current_stage": "custom_intake",
            "hook_candidates": [],
            "selected_hook_idx": None,
            "owner_overrides": {},
            "error_detail": None,
            "created_by": owner,
            "created_at": now.isoformat(),
        }
        if api_state.session_factory is not None:
            with api_state.session_factory() as session:
                row = GenerationJob(
                    job_id=job_id,
                    episode_id=None,
                    channel_profile_id=payload.channel_profile_id,
                    source_kind="custom_prompt",
                    concept_title=payload.title.strip(),
                    concept_payload_json=job_payload["concept_payload"],
                    recipe_json=job_payload["recipe"],
                    status="queued",
                    current_stage="custom_intake",
                    hook_candidates_json=[],
                    selected_hook_idx=None,
                    owner_overrides_json={},
                    created_by=owner,
                    created_at=now,
                )
                session.add(row)
                session.commit()
        else:
            api_state.jobs[job_id] = job_payload

        return concept_record

    @app.post(
        "/v1/jobs/preview-hooks",
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_bff_token)],
    )
    @app.post(
        "/api/v1/jobs/preview-hooks",
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_bff_token)],
    )
    async def preview_hooks(
        payload: PreviewHooksRequest,
        x_verified_owner: str | None = Header(default="owner", alias="X-Verified-Owner"),
    ) -> dict[str, object]:
        now = datetime.now(UTC)
        job_id = f"job_{secrets.token_hex(8)}"
        owner = (x_verified_owner or "owner").strip().lower()
        candidates = _build_default_hook_candidates(payload.concept_title)

        if api_state.session_factory is not None:
            with api_state.session_factory() as session:
                row = GenerationJob(
                    job_id=job_id,
                    episode_id=None,
                    channel_profile_id=payload.channel_profile_id,
                    source_kind=payload.source_kind,
                    concept_title=payload.concept_title,
                    concept_payload_json={},
                    recipe_json={**payload.recipe, "mode": "preview_hooks"},
                    status="awaiting_hook_pick",
                    current_stage="hook_tournament",
                    hook_candidates_json=candidates,
                    selected_hook_idx=None,
                    owner_overrides_json={},
                    created_by=owner,
                    created_at=now,
                )
                session.add(row)
                session.commit()
                return _serialize_job_row(row)

        job_doc: dict[str, Any] = {
            "job_id": job_id,
            "episode_id": None,
            "channel_profile_id": payload.channel_profile_id,
            "source_kind": payload.source_kind,
            "concept_title": payload.concept_title,
            "concept_payload": {},
            "recipe": {**payload.recipe, "mode": "preview_hooks"},
            "status": "awaiting_hook_pick",
            "current_stage": "hook_tournament",
            "hook_candidates": candidates,
            "selected_hook_idx": None,
            "owner_overrides": {},
            "error_detail": None,
            "created_by": owner,
            "created_at": now.isoformat(),
            "started_at": None,
            "completed_at": None,
        }
        api_state.jobs[job_id] = job_doc
        return job_doc

    @app.post(
        "/v1/jobs/generate",
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_bff_token)],
    )
    @app.post(
        "/api/v1/jobs/generate",
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_bff_token)],
    )
    async def create_generation_job(
        payload: GenerateJobRequest,
        x_verified_owner: str | None = Header(default="owner", alias="X-Verified-Owner"),
    ) -> dict[str, object]:
        now = datetime.now(UTC)
        job_id = f"job_{secrets.token_hex(8)}"
        episode_id = f"ep-{now.strftime('%Y%m%d')}-{secrets.token_hex(4)}"
        owner = (x_verified_owner or "owner").strip().lower()
        candidates = payload.hook_candidates or _build_default_hook_candidates(
            payload.concept_title
        )

        # Log implicit pairwise hook preferences when owner picked 1 hook out of Best-of-5 (U20)
        implicit_prefs: list[dict[str, Any]] = []
        if payload.selected_hook_idx is not None and len(candidates) > 1:
            chosen = next(
                (c for c in candidates if c.get("index") == payload.selected_hook_idx),
                None,
            )
            if chosen is not None:
                for other in candidates:
                    if other.get("index") == payload.selected_hook_idx:
                        continue
                    implicit_prefs.append(
                        {
                            "pref_id": f"pref_{secrets.token_hex(8)}",
                            "channel_profile_id": payload.channel_profile_id,
                            "comparison_kind": "hook_pick",
                            "prompt_context": payload.concept_title,
                            "chosen_ref": f"{job_id}:hook_{chosen.get('index')}",
                            "chosen_payload": chosen,
                            "rejected_ref": f"{job_id}:hook_{other.get('index')}",
                            "rejected_payload": other,
                            "reason_tags": ["implicit_hook_tournament_pick"],
                            "labeled_by": owner,
                            "created_at": now.isoformat(),
                        }
                    )

        if api_state.session_factory is not None:
            with api_state.session_factory() as session:
                row = GenerationJob(
                    job_id=job_id,
                    episode_id=episode_id,
                    channel_profile_id=payload.channel_profile_id,
                    source_kind=payload.source_kind,
                    concept_title=payload.concept_title,
                    concept_payload_json=payload.concept_payload,
                    recipe_json=payload.recipe,
                    status="queued",
                    current_stage="script_compile",
                    hook_candidates_json=candidates,
                    selected_hook_idx=payload.selected_hook_idx,
                    owner_overrides_json=payload.owner_overrides,
                    created_by=owner,
                    created_at=now,
                )
                session.add(row)
                for pref in implicit_prefs:
                    session.add(
                        HumanPreference(
                            pref_id=pref["pref_id"],
                            channel_profile_id=pref["channel_profile_id"],
                            comparison_kind=pref["comparison_kind"],
                            prompt_context=pref["prompt_context"],
                            chosen_ref=pref["chosen_ref"],
                            chosen_payload=pref["chosen_payload"],
                            rejected_ref=pref["rejected_ref"],
                            rejected_payload=pref["rejected_payload"],
                            reason_tags_json=pref["reason_tags"],
                            labeled_by=owner,
                            created_at=now,
                        )
                    )
                session.commit()
                return _serialize_job_row(row)

        api_state.human_preferences.extend(implicit_prefs)
        job_doc: dict[str, Any] = {
            "job_id": job_id,
            "episode_id": episode_id,
            "channel_profile_id": payload.channel_profile_id,
            "source_kind": payload.source_kind,
            "concept_title": payload.concept_title,
            "concept_payload": payload.concept_payload,
            "recipe": payload.recipe,
            "status": "queued",
            "current_stage": "script_compile",
            "hook_candidates": candidates,
            "selected_hook_idx": payload.selected_hook_idx,
            "owner_overrides": payload.owner_overrides,
            "error_detail": None,
            "created_by": owner,
            "created_at": now.isoformat(),
            "started_at": None,
            "completed_at": None,
        }
        api_state.jobs[job_id] = job_doc
        return job_doc

    @app.get("/v1/jobs", dependencies=[Depends(require_bff_token)])
    @app.get("/api/v1/jobs", dependencies=[Depends(require_bff_token)])
    async def list_generation_jobs() -> dict[str, object]:
        if api_state.session_factory is not None:
            with api_state.session_factory() as session:
                rows = session.scalars(
                    select(GenerationJob).order_by(GenerationJob.created_at.desc()).limit(50)
                ).all()
                return {"jobs": [_serialize_job_row(r) for r in rows]}
        ordered = sorted(
            api_state.jobs.values(),
            key=lambda item: str(item.get("created_at", "")),
            reverse=True,
        )
        return {"jobs": ordered}

    @app.get("/v1/jobs/{job_id}", dependencies=[Depends(require_bff_token)])
    @app.get("/api/v1/jobs/{job_id}", dependencies=[Depends(require_bff_token)])
    async def get_generation_job(job_id: str) -> dict[str, object]:
        if api_state.session_factory is not None:
            with api_state.session_factory() as session:
                row = session.scalar(select(GenerationJob).where(GenerationJob.job_id == job_id))
                if row is None:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail=f"GenerationJob not found: {job_id}",
                    )
                return _serialize_job_row(row)

        job_doc = api_state.jobs.get(job_id)
        if job_doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"GenerationJob not found: {job_id}",
            )
        return job_doc

    # --- Phase 10A Authenticated RFC 9110 Single-Range 206 Media Streaming (U20) ---

    @app.get("/v1/media/{episode_id}/{variant}", dependencies=[Depends(require_bff_token)])
    @app.get("/api/v1/media/{episode_id}/{variant}", dependencies=[Depends(require_bff_token)])
    async def stream_review_media(
        episode_id: str,
        variant: str,
        range_header: str | None = Header(default=None, alias="Range"),
    ) -> StreamingResponse:
        file_path, media_type = _resolve_confined_media_path(
            api_state.review_out_dir, episode_id, variant
        )
        file_size = file_path.stat().st_size

        base_headers = {
            "Accept-Ranges": "bytes",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
            "Cross-Origin-Resource-Policy": "same-origin",
        }

        if range_header is not None:
            start, end = _parse_single_byte_range(range_header, file_size)
            chunk_len = (end - start) + 1
            return StreamingResponse(
                _stream_file_slice(file_path, start=start, length=chunk_len),
                status_code=status.HTTP_206_PARTIAL_CONTENT,
                media_type=media_type,
                headers={
                    **base_headers,
                    "Content-Range": f"bytes {start}-{end}/{file_size}",
                    "Content-Length": str(chunk_len),
                },
            )

        return StreamingResponse(
            _stream_file_slice(file_path, start=0, length=file_size),
            status_code=status.HTTP_200_OK,
            media_type=media_type,
            headers={
                **base_headers,
                "Content-Length": str(file_size),
            },
        )

    # --- Phase 10C RL Human Preference & Manual Studio A/B Winner Capture ---

    @app.post(
        "/v1/reviews/feedback",
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_bff_token)],
    )
    @app.post(
        "/api/v1/reviews/feedback",
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_bff_token)],
    )
    async def record_review_feedback(
        payload: ReviewFeedbackRequest,
        x_verified_owner: str | None = Header(default="owner", alias="X-Verified-Owner"),
    ) -> dict[str, object]:
        now = datetime.now(UTC)
        pref_id = f"pref_{secrets.token_hex(8)}"
        owner = (x_verified_owner or "owner").strip().lower()
        chosen_ref = payload.chosen_ref or f"{payload.episode_id}:primary"
        chosen_payload: dict[str, Any] = {
            "episode_id": payload.episode_id,
            "thumbs": payload.thumbs,
            "rating_1_to_5": payload.rating_1_to_5,
        }
        rejected_payload = (
            {"episode_id": payload.episode_id, "rejected_ref": payload.rejected_ref}
            if payload.rejected_ref
            else None
        )
        elo_delta = 16.0 if payload.comparison_kind == "pairwise_ab" else None

        if api_state.session_factory is not None:
            with api_state.session_factory() as session:
                row = HumanPreference(
                    pref_id=pref_id,
                    channel_profile_id=payload.channel_profile_id,
                    comparison_kind=payload.comparison_kind,
                    prompt_context=f"review:{payload.episode_id}",
                    chosen_ref=chosen_ref,
                    chosen_payload=chosen_payload,
                    rejected_ref=payload.rejected_ref,
                    rejected_payload=rejected_payload,
                    rating_1_to_5=payload.rating_1_to_5,
                    reason_tags_json=payload.reason_tags,
                    reason_text=payload.reason_text,
                    elo_delta=elo_delta,
                    labeled_by=owner,
                    created_at=now,
                )
                session.add(row)
                session.commit()

        record: dict[str, Any] = {
            "pref_id": pref_id,
            "episode_id": payload.episode_id,
            "channel_profile_id": payload.channel_profile_id,
            "comparison_kind": payload.comparison_kind,
            "rating_1_to_5": payload.rating_1_to_5,
            "thumbs": payload.thumbs,
            "reason_tags": payload.reason_tags,
            "chosen_ref": chosen_ref,
            "rejected_ref": payload.rejected_ref,
            "labeled_by": owner,
            "created_at": now.isoformat(),
        }
        api_state.human_preferences.append(record)
        return record

    @app.post(
        "/v1/analytics/ab-winner",
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_bff_token)],
    )
    @app.post(
        "/api/v1/analytics/ab-winner",
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_bff_token)],
    )
    async def record_studio_ab_winner(
        payload: StudioAbWinnerRequest,
        x_verified_owner: str | None = Header(default="owner", alias="X-Verified-Owner"),
    ) -> dict[str, object]:
        if payload.winner_variant == payload.loser_variant:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="winner_variant and loser_variant must differ.",
            )
        now = datetime.now(UTC)
        pref_id = f"pref_{secrets.token_hex(8)}"
        owner = (x_verified_owner or "owner").strip().lower()
        chosen_ref = f"{payload.episode_id}:thumb:{payload.winner_variant}"
        rejected_ref = f"{payload.episode_id}:thumb:{payload.loser_variant}"
        elo_delta = round((payload.watch_time_share_pct - 50.0) * 0.6, 2)

        if api_state.session_factory is not None:
            with api_state.session_factory() as session:
                session.add(
                    HumanPreference(
                        pref_id=pref_id,
                        channel_profile_id=payload.channel_profile_id,
                        comparison_kind="youtube_studio_ab_thumbnail",
                        prompt_context=f"studio_ab:{payload.episode_id}",
                        chosen_ref=chosen_ref,
                        chosen_payload={
                            "variant": payload.winner_variant,
                            "watch_time_share_pct": payload.watch_time_share_pct,
                        },
                        rejected_ref=rejected_ref,
                        rejected_payload={"variant": payload.loser_variant},
                        reason_tags_json=["youtube_test_and_compare"],
                        elo_delta=elo_delta,
                        labeled_by=owner,
                        created_at=now,
                    )
                )
                session.commit()

        record = {
            "pref_id": pref_id,
            "episode_id": payload.episode_id,
            "comparison_kind": "youtube_studio_ab_thumbnail",
            "winner_variant": payload.winner_variant,
            "loser_variant": payload.loser_variant,
            "watch_time_share_pct": payload.watch_time_share_pct,
            "elo_delta": elo_delta,
            "created_at": now.isoformat(),
        }
        api_state.human_preferences.append(record)
        return record

    # --- Existing Ticket, Analytics, Security & Mac Bridge Routes ---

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
            "human_preferences_count": len(api_state.human_preferences),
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
