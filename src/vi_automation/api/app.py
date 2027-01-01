"""Model-free FastAPI backend (`vi-api`) enforcing constant-time X-Service-Token (Phase 7 & 10A)."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import re
import secrets
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from vi_automation.api.ollama_hooks import (
    OllamaTransport,
    build_deterministic_hook_candidates,
    count_allow_cloud_ai_domains,
    generate_ollama_hooks,
    load_models_inventory,
    probe_ollama_tags,
)
from vi_automation.db.models import (
    BeatRetentionCurve,
    ConfirmationTicketRow,
    Episode,
    EpisodeMetricsSnapshotRow,
    EpisodeStageCheckpoint,
    EpisodeTrajectory,
    GenerationJob,
    HumanPreference,
    LoreEntry,
    MediaAssetLedger,
    OAuthTokenStateRow,
    PublishOutboxRow,
    StoryCluster,
    TemplatePerformanceScoreRow,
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
    make_idempotency_key,
)
from vi_automation.security.disk_guard import DEFAULT_MIN_FREE_DISK_GB, check_disk_space
from vi_automation.security.gpu_arbiter import is_in_blackout_window
from vi_automation.sourcing.techradar_bridge import (
    EXCLUDED_SEGMENTS,
    FilesystemVaultReader,
    UntrustedVaultPathError,
)

_logger = logging.getLogger(__name__)
MAX_MAC_UPLOAD_BYTES = 50 * 1024 * 1024  # 50 MiB cap (VSEC-21 / VSEC-36)
_MEDIA_STREAM_CHUNK_BYTES = 256 * 1024  # 256 KiB chunked Range streaming (U20)
_SAFE_FILENAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_EPISODE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{2,127}$")
_SHA256_HEX_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_SINGLE_RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")

# Strict U20 / U37 media variant allowlist -> (candidate relative filenames, media_type)
_MEDIA_VARIANT_FILES: dict[str, tuple[tuple[str, ...], str]] = {
    "short_9x16_proxy": (("short_9x16_proxy.mp4", "short_9x16.mp4", "short.mp4"), "video/mp4"),
    "long_16x9_proxy": (("long_16x9_proxy.mp4", "long_16x9.mp4", "long.mp4"), "video/mp4"),
    "short_9x16_master": (("short_9x16_master.mp4", "master_9x16.mp4"), "video/mp4"),
    "review_beats": (("review-beats.jpg", "review_beats.jpg", "review-beats.png"), "image/jpeg"),
    "review_phone": (("review-phone.jpg", "review_phone.jpg", "review-phone.png"), "image/jpeg"),
    "preview_voice": (("narration.wav", "preview_voice.wav"), "audio/wav"),
    "storyboard_grid": (("storyboard-preview.jpg", "review-beats.jpg"), "image/jpeg"),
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


_ACTIVE_JOB_STATUSES: frozenset[str] = frozenset({"queued", "running"})

_ACTION_TO_STAGE: dict[str, str] = {
    "approve_draft": "approved_draft",
    "approve_scheduled": "approved_scheduled",
    "reject": "rejected",
}

_STARTER_CONCEPTS: tuple[dict[str, Any], ...] = (
    {
        "concept_id": "starter-cluster-local-slm-video",
        "source_kind": "cluster",
        "channel_profile_id": "tech_ai_explainers",
        "title": "Why a 6 GB Laptop GPU Can Now Outperform Cloud Video Pipelines",
        "summary": (
            "Walk through sequential VRAM handoff, 60fps browser compositing, and zero-cost "
            "offline storytelling."
        ),
        "source_count": 3,
        "status": "starter",
        "is_starter": True,
    },
    {
        "concept_id": "starter-cluster-science-light-trap",
        "source_kind": "cluster",
        "channel_profile_id": "curious_science_history",
        "title": "How Ancient Glassmakers Built Nano-Optics 1,600 Years Before Lasers",
        "summary": (
            "Explore the Lycurgus Cup dichroic nanoparticles and why Roman artisans stumbled "
            "onto plasmonic color."
        ),
        "source_count": 2,
        "status": "starter",
        "is_starter": True,
    },
    {
        "concept_id": "starter-vault-zero-trust-sandboxes",
        "source_kind": "techradar_vault",
        "channel_profile_id": "tech_ai_explainers",
        "title": "Inside a Zero-Trust AI Sandbox: Splitting Readers, Writers, and Publishers",
        "summary": (
            "Show how CaMeL dual-LLM isolation and no-network render containers stop prompt "
            "injection cold."
        ),
        "source_count": 1,
        "status": "starter",
        "is_starter": True,
    },
    {
        "concept_id": "starter-lore-orbital-tether-silence",
        "source_kind": "lore_bible",
        "channel_profile_id": "scifi_original_shorts",
        "title": "The Night Orbital Tether Zero Lost Gravity for Eleven Seconds",
        "summary": (
            "Original sci-fi short following Commander Mira during an impossible counterweight "
            "oscillation."
        ),
        "source_count": 1,
        "status": "starter",
        "is_starter": True,
    },
)


def _default_data_subdir(env_key: str, subdir_name: str) -> Path:
    configured = os.environ.get(env_key, "").strip()
    if configured:
        return Path(configured)
    docker_path = Path("/data") / subdir_name
    if docker_path.exists():
        return docker_path
    return Path("data") / subdir_name


def _default_status_dir() -> Path:
    return _default_data_subdir("VI_STATUS_DIR", "status")


def _default_review_out_dir() -> Path:
    return _default_data_subdir("VI_REVIEW_OUT_DIR", "review-out")


def _default_mac_uploads_dir() -> Path:
    return _default_data_subdir("VI_MAC_UPLOADS_DIR", "mac-uploads")


def _default_render_bundles_dir() -> Path:
    return _default_data_subdir("VI_RENDER_BUNDLES_DIR", "render-bundles")


_STAGE_3D_STYLES: frozenset[str] = frozenset({"explainer_3d", "character_story_3d"})
_ALLOWED_CAST_PRESETS: frozenset[str] = frozenset(
    {"auto", "solo_host", "duo_story", "explainer_mannequin"}
)
_ALLOWED_STARTING_SETS: frozenset[str] = frozenset(
    {
        "auto",
        "set_living_room_warm",
        "set_airplane_cabin",
        "set_world_map_aerial",
        "set_office_desk",
        "set_street_sidewalk",
        "set_studio_limbo",
    }
)
_ALLOWED_CAPTION_STYLES: frozenset[str] = frozenset({"shorts_clean", "karaoke_gold"})
_DIEGETIC_BRAND_DISALLOWED_RE = re.compile(r"[^A-Za-z0-9 &\-]")


def _sanitize_diegetic_brand_text(raw: Any) -> str | None:
    if not isinstance(raw, str):
        return None
    cleaned = _DIEGETIC_BRAND_DISALLOWED_RE.sub("", raw)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()[:24]
    return cleaned or None


def _normalize_phase14_recipe(
    recipe: dict[str, Any],
    *,
    studio_style: str | None = None,
    cast_preset: str | None = None,
    starting_set: str | None = None,
    caption_style: str | None = None,
    diegetic_brand_text: str | None = None,
) -> dict[str, Any]:
    merged = dict(recipe)
    resolved_style = str(
        studio_style or merged.get("studio_style") or merged.get("studioStyle") or "auto_mix"
    ).strip()
    if not resolved_style:
        resolved_style = "auto_mix"
    merged["studio_style"] = resolved_style

    raw_cast = str(
        cast_preset or merged.get("cast_preset") or merged.get("castPreset") or "auto"
    ).strip()
    merged["cast_preset"] = raw_cast if raw_cast in _ALLOWED_CAST_PRESETS else "auto"

    raw_set = str(
        starting_set or merged.get("starting_set") or merged.get("startingSet") or "auto"
    ).strip()
    merged["starting_set"] = raw_set if raw_set in _ALLOWED_STARTING_SETS else "auto"

    default_caption = "shorts_clean" if resolved_style in _STAGE_3D_STYLES else "karaoke_gold"
    raw_caption = str(
        caption_style
        or merged.get("caption_style")
        or merged.get("captionStyle")
        or default_caption
    ).strip()
    merged["caption_style"] = (
        raw_caption if raw_caption in _ALLOWED_CAPTION_STYLES else default_caption
    )

    raw_brand = (
        diegetic_brand_text
        if diegetic_brand_text is not None
        else merged.get("diegetic_brand_text", merged.get("diegeticBrandText"))
    )
    sanitized_brand = _sanitize_diegetic_brand_text(raw_brand)
    if sanitized_brand is not None:
        merged["diegetic_brand_text"] = sanitized_brand
    else:
        merged.pop("diegetic_brand_text", None)

    return merged


def _read_confined_json_file(
    root_dir: Path, episode_id: str, filename: str
) -> dict[str, Any] | None:
    """Safely load `root_dir/episode_id/filename` as JSON with O_NOFOLLOW confinement."""
    if not root_dir.exists() or root_dir.is_symlink():
        return None
    ep_dir = root_dir / episode_id
    if not ep_dir.exists() or ep_dir.is_symlink() or not ep_dir.is_dir():
        return None
    candidate = ep_dir / filename
    if not candidate.exists() or candidate.is_symlink() or not candidate.is_file():
        return None
    try:
        root_resolved = root_dir.resolve()
        resolved = candidate.resolve()
        if not resolved.is_relative_to(root_resolved):
            return None
        open_flags = os.O_RDONLY
        if hasattr(os, "O_NOFOLLOW"):
            open_flags |= os.O_NOFOLLOW
        fd = os.open(resolved, open_flags)
        with os.fdopen(fd, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def _inspect_media_availability(review_out_dir: Path, episode_id: str) -> dict[str, bool]:
    """Safely check which preview/master artifacts exist without following symlinks."""
    availability = {variant: False for variant in _MEDIA_VARIANT_FILES}
    if not _EPISODE_ID_RE.match(episode_id):
        return availability
    if not review_out_dir.exists() or review_out_dir.is_symlink():
        return availability

    episode_dir = review_out_dir / episode_id
    if not episode_dir.exists() or episode_dir.is_symlink() or not episode_dir.is_dir():
        return availability

    root_resolved = review_out_dir.resolve()
    if not episode_dir.resolve().is_relative_to(root_resolved):
        return availability

    for variant, (filenames, _media_type) in _MEDIA_VARIANT_FILES.items():
        for candidate_name in filenames:
            candidate = episode_dir / candidate_name
            if candidate.is_symlink():
                continue
            if candidate.exists() and candidate.is_file():
                try:
                    if candidate.resolve().is_relative_to(root_resolved):
                        availability[variant] = True
                        break
                except OSError:
                    continue
    return availability


def _normalize_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _build_default_hook_candidates(title: str) -> list[dict[str, Any]]:
    return build_deterministic_hook_candidates(title)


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
    notes: str = Field(default="", max_length=4000)
    target_format: Literal["short_9x16", "long_16x9", "mini_film_16x9"] = "short_9x16"
    studio_style: str | None = Field(default=None, max_length=64)
    production_mode: Literal["preview_first", "full_autopilot"] | None = None
    recipe: dict[str, Any] = Field(default_factory=dict)


class ApproveCinemaRequest(BaseModel):
    """Mode A owner approval payload transitioning storyboard preview to full cinema render."""

    model_config = ConfigDict(extra="forbid")

    owner_overrides: dict[str, Any] = Field(default_factory=dict)


class GenerateJobRequest(BaseModel):
    """Concept Studio request queueing a persistent `GenerationJob` for `vi-worker`."""

    model_config = ConfigDict(extra="forbid")

    channel_profile_id: str = Field(min_length=2, max_length=64)
    source_kind: Literal["cluster", "techradar_vault", "lore_bible", "custom_prompt"] = "cluster"
    concept_title: str = Field(min_length=3, max_length=512)
    concept_payload: dict[str, Any] = Field(default_factory=dict)
    recipe: dict[str, Any] = Field(default_factory=dict)
    studio_style: str | None = Field(default=None, max_length=64)
    cast_preset: Literal["auto", "solo_host", "duo_story", "explainer_mannequin"] | None = None
    starting_set: (
        Literal[
            "auto",
            "set_living_room_warm",
            "set_airplane_cabin",
            "set_world_map_aerial",
            "set_office_desk",
            "set_street_sidewalk",
            "set_studio_limbo",
        ]
        | None
    ) = None
    caption_style: Literal["shorts_clean", "karaoke_gold"] | None = None
    diegetic_brand_text: str | None = Field(default=None, max_length=24)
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
    render_bundles_dir: Path = Path("data/render-bundles")
    model_catalog_path: Path = Path("config/model_catalog.yaml")
    status_dir: Path = Path("data/status")
    allow_cloud_ai_path: Path = Path("infra/squid/allow_cloud_ai.txt")
    ollama_base_url: str | None = None
    ollama_client: OllamaTransport | None = None
    techradar_vault_dir: Path | None = None
    disk_usage_fn: Callable[[Path], Any] | None = None
    blackout_checker: Callable[[], bool] | None = None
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


def _get_nvme_stats(api_state: ApiState) -> tuple[float, float]:
    """Return `(nvme_free_gb, nvme_total_gb)` for the data partition without failing."""
    candidates = (
        api_state.review_out_dir,
        api_state.review_out_dir.parent,
        Path("/data"),
        Path("."),
    )
    target = next((p for p in candidates if p.exists()), Path("."))
    try:
        disk = check_disk_space(
            target,
            min_free_gb=DEFAULT_MIN_FREE_DISK_GB,
            usage_fn=api_state.disk_usage_fn,
            raise_on_low=False,
        )
        total_gb = round(disk.total_bytes / (1024**3), 2)
        return disk.free_gb, total_gb
    except OSError:
        return 0.0, 0.0


def _is_gpu_blackout_active(api_state: ApiState) -> bool:
    if api_state.blackout_checker is not None:
        return bool(api_state.blackout_checker())
    return is_in_blackout_window()


def _compute_preview_ready(review_out_dir: Path | None, episode_id: str | None) -> bool:
    if review_out_dir is None or not episode_id:
        return False
    avail = _inspect_media_availability(review_out_dir, episode_id)
    return bool(avail.get("preview_voice") or avail.get("storyboard_grid"))


def _enrich_job_payload(
    job_doc: dict[str, Any], *, review_out_dir: Path | None = None
) -> dict[str, Any]:
    recipe = job_doc.get("recipe") if isinstance(job_doc.get("recipe"), dict) else {}
    studio_style = str(recipe.get("studio_style") or "auto_mix")
    production_mode = str(recipe.get("production_mode") or "full_autopilot")
    viral_report = recipe.get("viral_critic_report")
    viral_score = recipe.get("viral_critic_score")
    if viral_score is None and isinstance(viral_report, dict):
        viral_score = viral_report.get("total_score")
    episode_id = job_doc.get("episode_id")
    preview_ready = _compute_preview_ready(review_out_dir, str(episode_id) if episode_id else None)
    enriched = dict(job_doc)
    enriched["studio_style"] = studio_style
    enriched["production_mode"] = production_mode
    enriched["genre_pack"] = recipe.get("genre_pack")
    enriched["render_mode"] = recipe.get("render_mode")
    enriched["cast_preset"] = recipe.get("cast_preset", "auto")
    enriched["starting_set"] = recipe.get("starting_set", "auto")
    enriched["caption_style"] = recipe.get(
        "caption_style",
        "shorts_clean" if studio_style in _STAGE_3D_STYLES else "karaoke_gold",
    )
    enriched["diegetic_brand_text"] = recipe.get("diegetic_brand_text")
    enriched["viral_critic_score"] = viral_score
    enriched["viral_critic_report"] = viral_report if isinstance(viral_report, dict) else None
    enriched["preview_ready"] = preview_ready
    return enriched


def _serialize_job_row(row: GenerationJob, *, review_out_dir: Path | None = None) -> dict[str, Any]:
    base: dict[str, Any] = {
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
    return _enrich_job_payload(base, review_out_dir=review_out_dir)


def _extract_visual_grammars(spec: dict[str, Any]) -> list[str]:
    raw_grammars = spec.get("visual_grammars")
    if isinstance(raw_grammars, list):
        return [str(g) for g in raw_grammars if g]
    beats = spec.get("beats")
    if isinstance(beats, list):
        seen: list[str] = []
        for beat in beats:
            if not isinstance(beat, dict):
                continue
            grammar = beat.get("visual_grammar") or beat.get("frame_style")
            if grammar and str(grammar) not in seen:
                seen.append(str(grammar))
        return seen
    return []


def _serialize_db_episode(
    row: Episode,
    *,
    review_out_dir: Path,
    outbox: PublishOutboxRow | None = None,
    checkpoint_sha: str | None = None,
    assets: list[MediaAssetLedger] | None = None,
) -> dict[str, Any]:
    spec = row.story_spec_json if isinstance(row.story_spec_json, dict) else {}
    media_availability = _inspect_media_availability(review_out_dir, row.episode_id)

    artifact_sha = ""
    if outbox is not None and outbox.artifact_sha256:
        artifact_sha = outbox.artifact_sha256
    elif isinstance(spec.get("artifact_sha256"), str) and spec["artifact_sha256"]:
        artifact_sha = spec["artifact_sha256"]
    elif checkpoint_sha:
        artifact_sha = checkpoint_sha

    raw_formats = spec.get("formats") or spec.get("target_formats")
    if isinstance(raw_formats, list) and raw_formats:
        formats = [str(f) for f in raw_formats if f]
    else:
        formats = []
        if media_availability["short_9x16_proxy"] or media_availability["short_9x16_master"]:
            formats.append("short_9x16")
        if media_availability["long_16x9_proxy"]:
            formats.append("long_16x9")
        if not formats:
            formats = ["short_9x16"]

    qa_layers = spec.get("qa_layers")
    if not isinstance(qa_layers, (dict, list)):
        qa_layers = spec.get("qa_summary") if isinstance(spec.get("qa_summary"), dict) else {}

    license_ledger: list[dict[str, Any]]
    raw_ledger = spec.get("license_ledger")
    if isinstance(raw_ledger, list) and raw_ledger:
        license_ledger = [item for item in raw_ledger if isinstance(item, dict)]
    elif assets:
        license_ledger = [
            {
                "asset_id": a.asset_id,
                "source_platform": a.source_platform,
                "license_code": a.license_code,
                "commercial_cleared": a.commercial_cleared,
                "attribution_line": a.attribution_line,
            }
            for a in assets
        ]
    else:
        license_ledger = []

    viral_report = spec.get("viral_critic_report")
    viral_score = spec.get("viral_critic_score")
    if viral_score is None and isinstance(viral_report, dict):
        viral_score = viral_report.get("total_score")
    studio_style = str(spec.get("studio_style") or "auto_mix")

    return {
        "episode_id": row.episode_id,
        "title": row.title,
        "channel_profile_id": row.channel_profile_id,
        "stage": row.status,
        "status": row.status,
        "studio_style": studio_style,
        "genre_pack": spec.get("genre_pack"),
        "render_mode": spec.get("render_mode"),
        "viral_critic_score": viral_score,
        "artifact_sha256": artifact_sha,
        "formats": formats,
        "visual_grammars": _extract_visual_grammars(spec),
        "qa_layers": qa_layers,
        "license_ledger": license_ledger,
        "synthetic_media_disclosure": bool(row.contains_realistic_synthetic_media),
        "contains_synthetic_media": bool(row.contains_realistic_synthetic_media),
        "duration_sec": spec.get("duration_sec"),
        "fps": spec.get("fps"),
        "media_availability": media_availability,
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat() if row.updated_at else row.created_at.isoformat(),
    }


def _serialize_memory_episode(entry: PublishOutboxEntry, *, review_out_dir: Path) -> dict[str, Any]:
    dumped = entry.model_dump(mode="json")
    media_availability = _inspect_media_availability(review_out_dir, entry.episode_id)
    dumped.setdefault("stage", entry.status.value)
    dumped.setdefault("channel_profile_id", "tech_ai_explainers")
    dumped.setdefault("formats", [entry.platform.value])
    dumped.setdefault("visual_grammars", [])
    dumped.setdefault("qa_layers", {})
    dumped.setdefault("license_ledger", [])
    dumped.setdefault("synthetic_media_disclosure", entry.contains_synthetic_media)
    dumped["media_availability"] = media_availability
    return dumped


def _query_db_episodes(
    session: Session, *, review_out_dir: Path, limit: int = 50
) -> list[dict[str, Any]]:
    rows = session.scalars(select(Episode).order_by(Episode.created_at.desc()).limit(limit)).all()
    if not rows:
        return []

    episode_ids = [r.episode_id for r in rows]
    ep_pk_ids = [r.id for r in rows]

    outbox_rows = session.scalars(
        select(PublishOutboxRow)
        .where(PublishOutboxRow.episode_id.in_(episode_ids))
        .order_by(PublishOutboxRow.updated_at.desc())
    ).all()
    outbox_by_ep: dict[str, PublishOutboxRow] = {}
    for ob in outbox_rows:
        outbox_by_ep.setdefault(ob.episode_id, ob)

    ckpt_rows = session.scalars(
        select(EpisodeStageCheckpoint)
        .where(
            EpisodeStageCheckpoint.episode_id.in_(episode_ids),
            EpisodeStageCheckpoint.artifact_sha256.is_not(None),
        )
        .order_by(EpisodeStageCheckpoint.updated_at.desc())
    ).all()
    ckpt_sha_by_ep: dict[str, str] = {}
    for ckpt in ckpt_rows:
        if ckpt.artifact_sha256:
            ckpt_sha_by_ep.setdefault(ckpt.episode_id, ckpt.artifact_sha256)

    asset_rows = session.scalars(
        select(MediaAssetLedger).where(MediaAssetLedger.episode_id.in_(ep_pk_ids))
    ).all()
    assets_by_ep_pk: dict[int, list[MediaAssetLedger]] = {}
    for asset in asset_rows:
        if asset.episode_id is not None:
            assets_by_ep_pk.setdefault(asset.episode_id, []).append(asset)

    return [
        _serialize_db_episode(
            row,
            review_out_dir=review_out_dir,
            outbox=outbox_by_ep.get(row.episode_id),
            checkpoint_sha=ckpt_sha_by_ep.get(row.episode_id),
            assets=assets_by_ep_pk.get(row.id),
        )
        for row in rows
    ]


def _serialize_snapshot_row(row: EpisodeMetricsSnapshotRow) -> dict[str, Any]:
    return {
        "snapshot_id": row.snapshot_id,
        "episode_id": row.episode_id,
        "platform": row.platform,
        "window": row.window,
        "creator_content_type": row.creator_content_type,
        "views": row.views,
        "estimated_minutes_watched": row.estimated_minutes_watched,
        "average_view_percentage": row.average_view_percentage,
        "subscribers_gained": row.subscribers_gained,
        "estimated_revenue_usd": row.estimated_revenue_usd,
        "reels_skip_rate": row.reels_skip_rate,
        "ig_reels_avg_watch_time_s": row.ig_reels_avg_watch_time_s,
        "reach": row.reach,
        "saved": row.saved,
        "shares": row.shares,
        "captured_at": row.captured_at.isoformat(),
    }


def _serialize_template_score_row(row: TemplatePerformanceScoreRow) -> dict[str, Any]:
    return {
        "profile_id": row.profile_id,
        "visual_grammar_key": row.visual_grammar_key,
        "hook_archetype": row.hook_archetype,
        "alpha": row.alpha,
        "beta": row.beta,
        "ewma_reward": row.ewma_reward,
        "sample_count": row.sample_count,
        "updated_at": row.updated_at.isoformat(),
    }


def _serialize_oauth_row(row: OAuthTokenStateRow) -> dict[str, Any]:
    return {
        "provider": row.provider,
        "mode": row.mode,
        "issued_at": row.issued_at.isoformat(),
        "expires_at": row.expires_at.isoformat(),
        "refresh_at_day": row.refresh_at_day,
        "needs_refresh": row.needs_refresh,
        "warning_message": row.warning_message,
    }


_HTML_TAG_STRIP_RE = re.compile(r"<[^>]+>")
_URL_STRIP_RE = re.compile(r"(?:https?://|ftp://|www\.)\S+", re.IGNORECASE)
_NODE_ID_CLEAN_RE = re.compile(r"[^a-z0-9_]+")


def _clean_diagram_text(raw: str, max_len: int) -> str:
    no_html = _HTML_TAG_STRIP_RE.sub("", str(raw or ""))
    no_url = _URL_STRIP_RE.sub("", no_html)
    collapsed = re.sub(r"\s+", " ", no_url).strip()
    return collapsed[:max_len] or "Scene"


def _load_vault_concepts(vault_dir: Path | None, limit: int = 12) -> list[dict[str, Any]]:
    """Read up to *limit* verified .md notes from TechRadarBrain vault (zero Clippings/)."""
    if vault_dir is None or not vault_dir.exists() or vault_dir.is_symlink():
        return []
    reader = FilesystemVaultReader(vault_dir)
    candidates: list[tuple[float, str]] = []
    for dirpath, dirnames, filenames in os.walk(vault_dir, followlinks=False):
        cur = Path(dirpath)
        dirnames[:] = [
            d
            for d in sorted(dirnames)
            if d.lower() not in EXCLUDED_SEGMENTS and not (cur / d).is_symlink()
        ]
        for filename in sorted(filenames):
            if not filename.lower().endswith(".md"):
                continue
            fpath = cur / filename
            if fpath.is_symlink():
                continue
            try:
                mtime = fpath.stat().st_mtime
                rel = fpath.relative_to(vault_dir).as_posix()
                candidates.append((mtime, rel))
            except OSError:
                continue

    candidates.sort(key=lambda item: item[0], reverse=True)
    items: list[dict[str, Any]] = []
    for _mtime, rel in candidates:
        if len(items) >= limit:
            break
        try:
            note = reader.read_note(rel)
        except (UntrustedVaultPathError, OSError):
            continue
        slug = hashlib.sha256(note.relative_path.encode("utf-8")).hexdigest()[:12]
        snippet = re.sub(r"\s+", " ", note.body.strip())[:220]
        items.append(
            {
                "concept_id": f"vault-{slug}",
                "source_kind": "techradar_vault",
                "channel_profile_id": "tech_ai_explainers",
                "title": note.title,
                "summary": snippet,
                "source_count": 1,
                "status": "vault_verified",
                "is_starter": False,
                "vault_path": note.relative_path,
            }
        )
    return items


def _build_episode_diagram(episode_id: str, title: str, spec: dict[str, Any]) -> dict[str, Any]:
    """Build strict DiagramSpec dict using story-engine builder when available."""
    try:
        from vi_automation.pipeline.diagram_spec import build_story_diagram

        payload = {"episode_id": episode_id, "title": title, **spec}
        diagram = build_story_diagram(payload)
        return diagram.model_dump(mode="json") if hasattr(diagram, "model_dump") else dict(diagram)
    except Exception as exc:
        _logger.debug("Falling back from build_story_diagram for %s: %s", episode_id, exc)

    beats_raw = spec.get("beats") if isinstance(spec.get("beats"), list) else []
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    for idx, beat in enumerate(beats_raw[:12]):
        if not isinstance(beat, dict):
            continue
        raw_id = str(beat.get("beat_id") or f"b{idx + 1}").lower()
        node_id = _NODE_ID_CLEAN_RE.sub("_", raw_id).strip("_")[:24] or f"b{idx + 1}"
        if any(n["id"] == node_id for n in nodes):
            node_id = f"b{idx + 1}"
        label = _clean_diagram_text(
            str(beat.get("on_screen_title") or beat.get("narration") or f"Beat {idx + 1}"), 44
        )
        group = _clean_diagram_text(str(beat.get("act") or beat.get("visual_engine") or ""), 24)
        nodes.append({"id": node_id, "label": label, "group": group or None, "citations": []})

    if len(nodes) < 2:
        nodes = [
            {
                "id": "hook",
                "label": _clean_diagram_text(title, 44),
                "group": "hook",
                "citations": [],
            },
            {"id": "reveal", "label": "Core Mechanism", "group": "climax", "citations": []},
            {"id": "payoff", "label": "Takeaway & Loop", "group": "payoff", "citations": []},
        ]
    for idx in range(len(nodes) - 1):
        edges.append({"src": nodes[idx]["id"], "dst": nodes[idx + 1]["id"], "label": "leads to"})

    return {
        "kind": "flowchart",
        "title": _clean_diagram_text(title, 80),
        "episode_id": episode_id,
        "nodes": nodes,
        "edges": edges[:18],
    }


def _build_fallback_graph(
    episodes: list[dict[str, Any]],
    vault_concepts: list[dict[str, Any]],
    *,
    query: str,
    limit: int,
) -> dict[str, Any]:
    needle = query.strip().lower()
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    node_ids: set[str] = set()

    def _add_node(nid: str, label: str, kind: str) -> None:
        if nid in node_ids or len(nodes) >= limit:
            return
        if needle and needle not in label.lower() and needle not in kind.lower():
            return
        node_ids.add(nid)
        nodes.append({"id": nid, "slug": nid, "label": label[:80], "kind": kind})

    for ep in episodes[:20]:
        ep_id = f"ep:{ep['episode_id']}"
        _add_node(ep_id, str(ep.get("title") or ep["episode_id"]), "episode")
        prof = str(ep.get("channel_profile_id") or "")
        if prof:
            prof_id = f"profile:{prof}"
            if prof_id not in node_ids and len(nodes) < limit:
                node_ids.add(prof_id)
                nodes.append({"id": prof_id, "slug": prof_id, "label": prof, "kind": "topic"})
            if ep_id in node_ids and prof_id in node_ids:
                edges.append({"src": ep_id, "dst": prof_id, "relation": "part_of", "weight": 1.0})

    for note in vault_concepts[:20]:
        nid = f"vault:{note['concept_id']}"
        _add_node(nid, str(note.get("title") or note["concept_id"]), "concept")

    return {"nodes": nodes, "edges": edges[: limit * 2], "source": "derived_fallback"}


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
        mac_uploads_dir=_default_mac_uploads_dir(),
        review_out_dir=_default_review_out_dir(),
        render_bundles_dir=_default_render_bundles_dir(),
        model_catalog_path=Path(
            os.environ.get("VI_MODEL_CATALOG_PATH", "config/model_catalog.yaml")
        ),
        status_dir=_default_status_dir(),
        allow_cloud_ai_path=Path(
            os.environ.get("VI_ALLOW_CLOUD_AI_PATH", "infra/squid/allow_cloud_ai.txt")
        ),
        ollama_base_url=os.environ.get("VI_OLLAMA_BASE_URL", "").strip() or None,
        techradar_vault_dir=(
            Path(os.environ["VI_TECHRADAR_VAULT_DIR"])
            if os.environ.get("VI_TECHRADAR_VAULT_DIR", "").strip()
            else None
        ),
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
        nvme_free_gb, nvme_total_gb = _get_nvme_stats(api_state)
        gpu_blackout_active = _is_gpu_blackout_active(api_state)

        if api_state.session_factory is not None:
            with api_state.session_factory() as session:
                episodes_list = _query_db_episodes(
                    session, review_out_dir=api_state.review_out_dir, limit=50
                )
                recent_job_rows = session.scalars(
                    select(GenerationJob).order_by(GenerationJob.created_at.desc()).limit(10)
                ).all()
                recent_jobs = [
                    _serialize_job_row(r, review_out_dir=api_state.review_out_dir)
                    for r in recent_job_rows
                ]
                active_jobs_count = int(
                    session.scalar(
                        select(func.count(GenerationJob.id)).where(
                            GenerationJob.status.in_(tuple(_ACTIVE_JOB_STATUSES))
                        )
                    )
                    or 0
                )
        else:
            episodes_list = [
                _serialize_memory_episode(ep, review_out_dir=api_state.review_out_dir)
                for ep in api_state.episodes.values()
            ]
            recent_jobs = [
                _enrich_job_payload(job, review_out_dir=api_state.review_out_dir)
                for job in sorted(
                    api_state.jobs.values(),
                    key=lambda item: str(item.get("created_at", "")),
                    reverse=True,
                )[:10]
            ]
            active_jobs_count = sum(
                1 for job in api_state.jobs.values() if job.get("status") in _ACTIVE_JOB_STATUSES
            )

        return {
            "tier": "pro_monetized" if api_state.allow_cloud_ai else "free_local",
            "allow_cloud_ai": api_state.allow_cloud_ai,
            "tailscale_funnel_enabled": False,
            "queued_episodes": len(episodes_list),
            "active_jobs_count": active_jobs_count,
            "episodes": episodes_list,
            "recent_jobs": recent_jobs,
            "nvme_free_gb": nvme_free_gb,
            "nvme_total_gb": nvme_total_gb,
            "nvme_hard_stop_gb": DEFAULT_MIN_FREE_DISK_GB,
            "gpu_blackout_active": gpu_blackout_active,
        }

    @app.get("/v1/episodes", dependencies=[Depends(require_bff_token)])
    @app.get("/api/v1/episodes", dependencies=[Depends(require_bff_token)])
    async def list_episodes() -> dict[str, object]:
        if api_state.session_factory is not None:
            with api_state.session_factory() as session:
                return {
                    "episodes": _query_db_episodes(
                        session, review_out_dir=api_state.review_out_dir, limit=100
                    )
                }
        return {
            "episodes": [
                _serialize_memory_episode(ep, review_out_dir=api_state.review_out_dir)
                for ep in api_state.episodes.values()
            ]
        }

    @app.get("/v1/episodes/{episode_id}", dependencies=[Depends(require_bff_token)])
    @app.get("/api/v1/episodes/{episode_id}", dependencies=[Depends(require_bff_token)])
    async def get_episode(episode_id: str) -> dict[str, object]:
        if not _EPISODE_ID_RE.match(episode_id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid episode_id format rejected (VSEC-24).",
            )
        if api_state.session_factory is not None:
            with api_state.session_factory() as session:
                row = session.scalar(select(Episode).where(Episode.episode_id == episode_id))
                if row is not None:
                    return _serialize_db_episode(row, review_out_dir=api_state.review_out_dir)
        ep = api_state.episodes.get(episode_id)
        if ep is not None:
            return _serialize_memory_episode(ep, review_out_dir=api_state.review_out_dir)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Episode not found: {episode_id}",
        )

    @app.get("/v1/episodes/{episode_id}/diagram", dependencies=[Depends(require_bff_token)])
    @app.get("/api/v1/episodes/{episode_id}/diagram", dependencies=[Depends(require_bff_token)])
    async def get_episode_diagram(episode_id: str) -> dict[str, object]:
        """Return sanitized read-only DiagramSpec JSON for an episode's causal beats."""
        if not _EPISODE_ID_RE.match(episode_id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid episode_id format rejected (VSEC-24).",
            )
        if api_state.session_factory is not None:
            with api_state.session_factory() as session:
                row = session.scalar(select(Episode).where(Episode.episode_id == episode_id))
                if row is not None:
                    spec = row.story_spec_json if isinstance(row.story_spec_json, dict) else {}
                    return _build_episode_diagram(row.episode_id, row.title, spec)
        ep = api_state.episodes.get(episode_id)
        if ep is not None:
            return _build_episode_diagram(ep.episode_id, ep.title, {})
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Episode not found: {episode_id}",
        )

    @app.get("/v1/episodes/{episode_id}/blocking", dependencies=[Depends(require_bff_token)])
    @app.get("/api/v1/episodes/{episode_id}/blocking", dependencies=[Depends(require_bff_token)])
    async def get_episode_blocking(episode_id: str) -> dict[str, object]:
        """Return Phase 14 `stage_blocking.json` for an episode (404 if none exists yet)."""
        if not _EPISODE_ID_RE.match(episode_id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid episode_id format rejected (VSEC-24).",
            )
        for root_dir in (api_state.render_bundles_dir, api_state.review_out_dir):
            loaded = _read_confined_json_file(root_dir, episode_id, "stage_blocking.json")
            if loaded is not None:
                return loaded
        if api_state.session_factory is not None:
            with api_state.session_factory() as session:
                row = session.scalar(select(Episode).where(Episode.episode_id == episode_id))
                if row is not None and isinstance(row.story_spec_json, dict):
                    embedded = row.story_spec_json.get("stage_blocking")
                    if isinstance(embedded, dict):
                        return embedded
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Stage blocking not found for episode: {episode_id}",
        )

    @app.get("/v1/graph", dependencies=[Depends(require_bff_token)])
    @app.get("/api/v1/graph", dependencies=[Depends(require_bff_token)])
    async def get_concept_graph(q: str = "", limit: int = 60) -> dict[str, object]:
        """Read-only 2-hop concept graph with graceful episode+vault fallback on fresh DBs."""
        capped_limit = max(1, min(limit, 120))
        episodes_list: list[dict[str, Any]] = []
        if api_state.session_factory is not None:
            with api_state.session_factory() as session:
                try:
                    from vi_automation.sourcing.concept_graph import query_concept_subgraph

                    sub = query_concept_subgraph(
                        session,
                        query=q,
                        limit_nodes=capped_limit,
                        limit_edges=capped_limit * 2,
                    )
                    if sub.get("nodes"):
                        return {**sub, "source": "postgres_kg"}
                except Exception as exc:
                    _logger.debug("Concept graph DB fallback triggered: %s", exc)
                episodes_list = _query_db_episodes(
                    session, review_out_dir=api_state.review_out_dir, limit=25
                )
        else:
            episodes_list = [
                _serialize_memory_episode(ep, review_out_dir=api_state.review_out_dir)
                for ep in api_state.episodes.values()
            ]
        vault_items = _load_vault_concepts(api_state.techradar_vault_dir, limit=12)
        return _build_fallback_graph(episodes_list, vault_items, query=q, limit=capped_limit)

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
        sha_lower = body.artifact_sha256.lower()
        entry = PublishOutboxEntry(
            outbox_id=f"outbox-{body.episode_id}",
            episode_id=body.episode_id,
            platform=body.platform,
            artifact_path=f"data/approved-exports/{body.episode_id}.mp4",
            artifact_sha256=sha_lower,
            status=PublishStatus.AWAITING_APPROVAL,
            contains_synthetic_media=body.contains_synthetic_media,
            title=body.title,
            created_at=now,
            updated_at=now,
        )
        api_state.episodes[body.episode_id] = entry
        if api_state.session_factory is not None:
            with api_state.session_factory() as session:
                ep_row = session.scalar(
                    select(Episode).where(Episode.episode_id == body.episode_id)
                )
                if ep_row is None:
                    session.add(
                        Episode(
                            episode_id=body.episode_id,
                            channel_profile_id=body.channel_profile_id,
                            title=body.title,
                            status="awaiting_ticket",
                            narrative_archetype="explainer",
                            hook_archetype="contrarian_stat",
                            story_spec_json={
                                "artifact_sha256": sha_lower,
                                "formats": [body.platform.value],
                            },
                            contains_realistic_synthetic_media=body.contains_synthetic_media,
                            created_at=now,
                            updated_at=now,
                        )
                    )
                else:
                    merged_spec = dict(ep_row.story_spec_json or {})
                    merged_spec["artifact_sha256"] = sha_lower
                    ep_row.story_spec_json = merged_spec
                    ep_row.title = body.title
                    ep_row.contains_realistic_synthetic_media = body.contains_synthetic_media
                    ep_row.updated_at = now

                idem_key = make_idempotency_key(body.episode_id, body.platform, sha_lower)
                ob_row = session.scalar(
                    select(PublishOutboxRow).where(PublishOutboxRow.idempotency_key == idem_key)
                )
                if ob_row is None:
                    session.add(
                        PublishOutboxRow(
                            outbox_id=entry.outbox_id,
                            episode_id=body.episode_id,
                            platform=body.platform.value,
                            artifact_path=entry.artifact_path,
                            artifact_sha256=sha_lower,
                            idempotency_key=idem_key,
                            status=PublishStatus.AWAITING_APPROVAL.value,
                            contains_synthetic_media=body.contains_synthetic_media,
                            title=body.title,
                            created_at=now,
                            updated_at=now,
                        )
                    )
                session.commit()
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
                            "is_starter": False,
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
                            "is_starter": False,
                        }
                    )
        vault_items = _load_vault_concepts(api_state.techradar_vault_dir, limit=12)
        items.extend(vault_items)
        if not items:
            items.extend(dict(card) for card in _STARTER_CONCEPTS)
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
        effective_format = str(payload.recipe.get("target_format") or payload.target_format)
        effective_style = str(
            payload.recipe.get("studio_style") or payload.studio_style or "auto_mix"
        )
        effective_mode = str(
            payload.recipe.get("production_mode") or payload.production_mode or "full_autopilot"
        )
        notes = payload.notes.strip()

        can_try_ollama = (
            bool(api_state.ollama_base_url) or api_state.ollama_client is not None
        ) and not _is_gpu_blackout_active(api_state)

        if can_try_ollama:
            candidates, hook_source = await generate_ollama_hooks(
                base_url=api_state.ollama_base_url,
                concept_title=payload.concept_title,
                notes=notes,
                target_format=effective_format,
                channel_profile_id=payload.channel_profile_id,
                studio_style=effective_style,
                client=api_state.ollama_client,
            )
        else:
            candidates = build_deterministic_hook_candidates(
                payload.concept_title,
                notes=notes,
                target_format=effective_format,
                channel_profile_id=payload.channel_profile_id,
            )
            hook_source = "deterministic_fallback"

        concept_payload = {"notes": notes} if notes else {}
        recipe_payload = {
            **payload.recipe,
            "mode": "preview_hooks",
            "target_format": effective_format,
            "studio_style": effective_style,
            "production_mode": effective_mode,
            "hook_source": hook_source,
        }

        if api_state.session_factory is not None:
            with api_state.session_factory() as session:
                row = GenerationJob(
                    job_id=job_id,
                    episode_id=None,
                    channel_profile_id=payload.channel_profile_id,
                    source_kind=payload.source_kind,
                    concept_title=payload.concept_title,
                    concept_payload_json=concept_payload,
                    recipe_json=recipe_payload,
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
                result = _serialize_job_row(row, review_out_dir=api_state.review_out_dir)
                result["hook_source"] = hook_source
                return result

        job_doc: dict[str, Any] = _enrich_job_payload(
            {
                "job_id": job_id,
                "episode_id": None,
                "channel_profile_id": payload.channel_profile_id,
                "source_kind": payload.source_kind,
                "concept_title": payload.concept_title,
                "concept_payload": concept_payload,
                "recipe": recipe_payload,
                "status": "awaiting_hook_pick",
                "current_stage": "hook_tournament",
                "hook_candidates": candidates,
                "hook_source": hook_source,
                "selected_hook_idx": None,
                "owner_overrides": {},
                "error_detail": None,
                "created_by": owner,
                "created_at": now.isoformat(),
                "started_at": None,
                "completed_at": None,
            },
            review_out_dir=api_state.review_out_dir,
        )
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

        recipe_payload = _normalize_phase14_recipe(
            {
                "studio_style": "auto_mix",
                "production_mode": "full_autopilot",
                **payload.recipe,
            },
            studio_style=payload.studio_style,
            cast_preset=payload.cast_preset,
            starting_set=payload.starting_set,
            caption_style=payload.caption_style,
            diegetic_brand_text=payload.diegetic_brand_text,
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
                    recipe_json=recipe_payload,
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
                return _serialize_job_row(row, review_out_dir=api_state.review_out_dir)

        api_state.human_preferences.extend(implicit_prefs)
        job_doc: dict[str, Any] = _enrich_job_payload(
            {
                "job_id": job_id,
                "episode_id": episode_id,
                "channel_profile_id": payload.channel_profile_id,
                "source_kind": payload.source_kind,
                "concept_title": payload.concept_title,
                "concept_payload": payload.concept_payload,
                "recipe": recipe_payload,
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
            },
            review_out_dir=api_state.review_out_dir,
        )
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
                return {
                    "jobs": [
                        _serialize_job_row(r, review_out_dir=api_state.review_out_dir) for r in rows
                    ]
                }
        ordered = [
            _enrich_job_payload(job, review_out_dir=api_state.review_out_dir)
            for job in sorted(
                api_state.jobs.values(),
                key=lambda item: str(item.get("created_at", "")),
                reverse=True,
            )
        ]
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
                return _serialize_job_row(row, review_out_dir=api_state.review_out_dir)

        job_doc = api_state.jobs.get(job_id)
        if job_doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"GenerationJob not found: {job_id}",
            )
        return _enrich_job_payload(job_doc, review_out_dir=api_state.review_out_dir)

    @app.post("/v1/jobs/{job_id}/approve-cinema", dependencies=[Depends(require_bff_token)])
    @app.post("/api/v1/jobs/{job_id}/approve-cinema", dependencies=[Depends(require_bff_token)])
    async def approve_cinema_render(
        job_id: str,
        payload: ApproveCinemaRequest | None = None,
    ) -> dict[str, object]:
        """Approve a Mode A storyboard+voice preview to resume full 3D/60fps cinema render (U37)."""
        overrides = payload.owner_overrides if payload is not None else {}
        allowed_states = {"awaiting_cinema_approval", "failed"}

        if api_state.session_factory is not None:
            with api_state.session_factory() as session:
                row = session.scalar(select(GenerationJob).where(GenerationJob.job_id == job_id))
                if row is None:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail=f"GenerationJob not found: {job_id}",
                    )
                if row.status not in allowed_states:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=(
                            f"Job {job_id} is in status {row.status!r}, expected "
                            "'awaiting_cinema_approval' or 'failed'."
                        ),
                    )
                updated_recipe = dict(row.recipe_json or {})
                updated_recipe["cinema_approved"] = True
                if isinstance(overrides.get("studio_style"), str) and overrides["studio_style"]:
                    updated_recipe["studio_style"] = overrides["studio_style"]
                updated_overrides = dict(row.owner_overrides_json or {})
                updated_overrides.update(overrides)
                row.recipe_json = updated_recipe
                row.owner_overrides_json = updated_overrides
                row.status = "queued"
                row.current_stage = "render_cinema"
                row.error_detail = None
                session.commit()
                return _serialize_job_row(row, review_out_dir=api_state.review_out_dir)

        job_doc = api_state.jobs.get(job_id)
        if job_doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"GenerationJob not found: {job_id}",
            )
        if job_doc.get("status") not in allowed_states:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Job {job_id} is in status {job_doc.get('status')!r}, expected "
                    "'awaiting_cinema_approval' or 'failed'."
                ),
            )
        updated_recipe = dict(job_doc.get("recipe") or {})
        updated_recipe["cinema_approved"] = True
        if isinstance(overrides.get("studio_style"), str) and overrides["studio_style"]:
            updated_recipe["studio_style"] = overrides["studio_style"]
        updated_overrides = dict(job_doc.get("owner_overrides") or {})
        updated_overrides.update(overrides)
        job_doc["recipe"] = updated_recipe
        job_doc["owner_overrides"] = updated_overrides
        job_doc["status"] = "queued"
        job_doc["current_stage"] = "render_cinema"
        job_doc["error_detail"] = None
        enriched = _enrich_job_payload(job_doc, review_out_dir=api_state.review_out_dir)
        api_state.jobs[job_id] = enriched
        return enriched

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

        sha_lower = payload.artifact_sha256.lower()
        known_sha: str | None = None
        existing = api_state.episodes.get(payload.episode_id)
        if existing is not None:
            known_sha = existing.artifact_sha256.lower()
        elif api_state.session_factory is not None:
            with api_state.session_factory() as session:
                ob_row = session.scalar(
                    select(PublishOutboxRow)
                    .where(PublishOutboxRow.episode_id == payload.episode_id)
                    .order_by(PublishOutboxRow.updated_at.desc())
                )
                if ob_row is not None and ob_row.artifact_sha256:
                    known_sha = ob_row.artifact_sha256.lower()
                else:
                    ep_row = session.scalar(
                        select(Episode).where(Episode.episode_id == payload.episode_id)
                    )
                    if ep_row is not None and isinstance(ep_row.story_spec_json, dict):
                        spec_sha = ep_row.story_spec_json.get("artifact_sha256")
                        if isinstance(spec_sha, str) and _SHA256_HEX_RE.match(spec_sha):
                            known_sha = spec_sha.lower()

        if known_sha is not None and not hmac.compare_digest(known_sha, sha_lower):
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
            artifact_sha256=sha_lower,
            privacy_status=privacy,
            approved_by=owner,
            expires_at=expires_at,
        )
        ticket = ConfirmationTicket(
            ticket_id=ticket_id,
            episode_id=payload.episode_id,
            platform=payload.platform,
            artifact_sha256=sha_lower,
            privacy_status=privacy,
            approved_by=owner,
            created_at=now,
            expires_at=expires_at,
            consumed=False,
            signature=sig,
        )
        api_state.tickets[ticket_id] = ticket
        api_state.ticket_actions[ticket_id] = payload.action
        if api_state.session_factory is not None:
            with api_state.session_factory() as session:
                session.add(
                    ConfirmationTicketRow(
                        ticket_id=ticket_id,
                        episode_id=payload.episode_id,
                        platform=payload.platform.value,
                        artifact_sha256=sha_lower,
                        privacy_status=privacy,
                        approved_by=owner,
                        signature=sig,
                        consumed=False,
                        consumed_at=None,
                        created_at=now,
                        expires_at=expires_at,
                    )
                )
                session.commit()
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

        now = datetime.now(UTC)
        sha_lower = payload.artifact_sha256.lower()
        new_status = (
            PublishStatus.REJECTED if payload.action == "reject" else PublishStatus.APPROVED
        )
        new_stage = _ACTION_TO_STAGE[payload.action]

        if api_state.session_factory is not None:
            with api_state.session_factory() as session:
                t_row = session.scalar(
                    select(ConfirmationTicketRow).where(
                        ConfirmationTicketRow.ticket_id == payload.ticket_id
                    )
                )
                if t_row is not None:
                    if t_row.consumed:
                        raise HTTPException(
                            status_code=status.HTTP_409_CONFLICT,
                            detail="VSEC-35: Single-use confirmation ticket already consumed.",
                        )
                    if now >= _normalize_utc(t_row.expires_at):
                        raise HTTPException(
                            status_code=status.HTTP_410_GONE,
                            detail="VSEC-35: Confirmation ticket expired.",
                        )
                    if t_row.approved_by.strip().lower() != owner:
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail="VSEC-35: Ticket owner mismatch.",
                        )
                    expected_action = api_state.ticket_actions.get(payload.ticket_id)
                    action_ok = (
                        expected_action == payload.action
                        if expected_action is not None
                        else (
                            payload.action == "approve_scheduled"
                            if t_row.privacy_status == "scheduled"
                            else payload.action in {"approve_draft", "reject"}
                        )
                    )
                    if t_row.episode_id != payload.episode_id or not action_ok:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="VSEC-35: Ticket episode or action binding mismatch.",
                        )
                    if not hmac.compare_digest(t_row.artifact_sha256.lower(), sha_lower):
                        raise HTTPException(
                            status_code=status.HTTP_409_CONFLICT,
                            detail=(
                                "VSEC-38 CRITICAL: Artifact SHA-256 mismatch at ticket redemption."
                            ),
                        )

                    t_row.consumed = True
                    t_row.consumed_at = now

                    ep_row = session.scalar(
                        select(Episode).where(Episode.episode_id == payload.episode_id)
                    )
                    if ep_row is not None:
                        ep_row.status = new_stage
                        ep_row.updated_at = now

                    ob_row = session.scalar(
                        select(PublishOutboxRow)
                        .where(PublishOutboxRow.episode_id == payload.episode_id)
                        .order_by(PublishOutboxRow.updated_at.desc())
                    )
                    if ob_row is not None:
                        ob_row.status = new_status.value
                        ob_row.ticket_id = t_row.ticket_id
                        ob_row.updated_at = now

                    session.commit()

                    mem_ticket = api_state.tickets.get(payload.ticket_id)
                    if mem_ticket is not None:
                        api_state.tickets[payload.ticket_id] = mem_ticket.model_copy(
                            update={"consumed": True, "consumed_at": now}
                        )
                    existing_mem = api_state.episodes.get(payload.episode_id)
                    if existing_mem is not None:
                        api_state.episodes[payload.episode_id] = existing_mem.model_copy(
                            update={
                                "status": new_status,
                                "ticket_id": t_row.ticket_id,
                                "updated_at": now,
                            }
                        )

                    return {
                        "receipt_id": f"rcpt_{secrets.token_hex(10)}",
                        "ticket_id": t_row.ticket_id,
                        "episode_id": t_row.episode_id,
                        "status": new_status.value,
                        "new_stage": new_stage,
                        "consumed_at": now.isoformat(),
                    }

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
        if now >= _normalize_utc(ticket.expires_at):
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
        if not hmac.compare_digest(ticket.artifact_sha256, sha_lower):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="VSEC-38 CRITICAL: Artifact SHA-256 mismatch at ticket redemption.",
            )

        api_state.tickets[payload.ticket_id] = ticket.model_copy(
            update={"consumed": True, "consumed_at": now}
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
            "new_stage": new_stage,
            "consumed_at": now.isoformat(),
        }

    @app.get("/v1/analytics", dependencies=[Depends(require_bff_token)])
    @app.get("/api/v1/analytics", dependencies=[Depends(require_bff_token)])
    async def get_analytics() -> dict[str, object]:
        tag_counts: Counter[str] = Counter()
        if api_state.session_factory is not None:
            with api_state.session_factory() as session:
                snap_rows = session.scalars(
                    select(EpisodeMetricsSnapshotRow)
                    .order_by(EpisodeMetricsSnapshotRow.captured_at.desc())
                    .limit(100)
                ).all()
                score_rows = session.scalars(
                    select(TemplatePerformanceScoreRow)
                    .order_by(TemplatePerformanceScoreRow.ewma_reward.desc())
                    .limit(100)
                ).all()
                human_prefs_count = int(session.scalar(select(func.count(HumanPreference.id))) or 0)
                trajectories_count = int(
                    session.scalar(select(func.count(EpisodeTrajectory.id))) or 0
                )
                retention_curves_count = int(
                    session.scalar(select(func.count(BeatRetentionCurve.id))) or 0
                )
                recent_prefs = session.scalars(
                    select(HumanPreference).order_by(HumanPreference.created_at.desc()).limit(200)
                ).all()
                for pref in recent_prefs:
                    for tag in pref.reason_tags_json or []:
                        if tag:
                            tag_counts[str(tag)] += 1

                snapshots = [_serialize_snapshot_row(s) for s in snap_rows]
                template_scores = [_serialize_template_score_row(t) for t in score_rows]
        else:
            snapshots = [s.model_dump(mode="json") for s in api_state.analytics_snapshots]
            template_scores = [t.model_dump(mode="json") for t in api_state.template_scores]
            human_prefs_count = len(api_state.human_preferences)
            trajectories_count = 0
            retention_curves_count = 0
            for pref in api_state.human_preferences:
                for tag in pref.get("reason_tags", []) or []:
                    if tag:
                        tag_counts[str(tag)] += 1

        return {
            "snapshots": snapshots,
            "template_scores": template_scores,
            "human_preferences_count": human_prefs_count,
            "trajectories_count": trajectories_count,
            "retention_curves_count": retention_curves_count,
            "rl_progress": {
                "ratings_collected": human_prefs_count,
                "gepa_target": 25,
                "orpo_target": 100,
                "layer1_active": True,
                "layer2_ready": human_prefs_count >= 25,
                "layer3_ready": human_prefs_count >= 100,
                "recent_feedback_tags": dict(tag_counts),
            },
        }

    @app.get("/v1/models", dependencies=[Depends(require_bff_token)])
    @app.get("/api/v1/models", dependencies=[Depends(require_bff_token)])
    async def get_models_inventory() -> dict[str, object]:
        return await load_models_inventory(
            catalog_path=api_state.model_catalog_path,
            status_dir=api_state.status_dir,
            ollama_base_url=api_state.ollama_base_url,
            ollama_client=api_state.ollama_client,
        )

    @app.get("/v1/security", dependencies=[Depends(require_bff_token)])
    @app.get("/api/v1/security", dependencies=[Depends(require_bff_token)])
    async def get_security_posture() -> dict[str, object]:
        nvme_free_gb, _ = _get_nvme_stats(api_state)
        gpu_blackout_active = _is_gpu_blackout_active(api_state)
        ollama_connected, _ = await probe_ollama_tags(
            api_state.ollama_base_url,
            client=api_state.ollama_client,
        )
        allow_cloud_ai_domains_count = count_allow_cloud_ai_domains(api_state.allow_cloud_ai_path)

        oauth_tokens = [o.model_dump(mode="json") for o in api_state.oauth_statuses]
        if not oauth_tokens and api_state.session_factory is not None:
            with api_state.session_factory() as session:
                oauth_rows = session.scalars(select(OAuthTokenStateRow)).all()
                oauth_tokens = [_serialize_oauth_row(r) for r in oauth_rows]

        return {
            "allow_cloud_ai": api_state.allow_cloud_ai,
            "tailscale_funnel_enabled": False,
            "squid_proxy": "10.250.20.2:3128",
            "no_network_sandboxes": ["vi-intake-parser", "vi-clamav", "vi-renderer"],
            "oauth_tokens": oauth_tokens,
            "nvme_free_gb": nvme_free_gb,
            "gpu_blackout_active": gpu_blackout_active,
            "ollama_connected": ollama_connected,
            "allow_cloud_ai_domains_count": allow_cloud_ai_domains_count,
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
