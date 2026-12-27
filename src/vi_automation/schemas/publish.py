"""Publishing outbox, confirmation tickets, QA reports, and OAuth status schemas."""

from __future__ import annotations

import re
from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


class Platform(StrEnum):
    """Supported publish destinations."""

    YOUTUBE_LONG = "youtube_long"
    YOUTUBE_SHORT = "youtube_short"
    INSTAGRAM_REEL = "instagram_reel"
    DRY_RUN_EXPORT = "dry_run_export"


class PublishStatus(StrEnum):
    """Lifecycle state of a publish outbox row."""

    AWAITING_APPROVAL = "awaiting_approval"
    APPROVED = "approved"
    UPLOADING = "uploading"
    PUBLISHED = "published"
    FAILED = "failed"
    REJECTED = "rejected"


def make_idempotency_key(episode_id: str, platform: Platform, artifact_sha256: str) -> str:
    """Compute canonical upload idempotency key matching DB UNIQUE constraint."""
    return f"{episode_id}:{platform.value}:{artifact_sha256.lower()}"


class QACheckItem(BaseModel):
    """Single automated QA check outcome."""

    model_config = ConfigDict(extra="forbid")

    layer: str = Field(min_length=1)
    name: str = Field(min_length=1)
    passed: bool
    detail: str = ""


class QAReport(BaseModel):
    """5-layer automated QA verification report produced before publishing."""

    model_config = ConfigDict(extra="forbid")

    episode_id: str = Field(min_length=1)
    artifact_sha256: str = Field(min_length=64, max_length=64)
    passed: bool
    lufs_integrated: float | None = None
    true_peak_dbtp: float | None = None
    duration_s: float | None = Field(default=None, gt=0.0)
    width: int | None = Field(default=None, gt=0)
    height: int | None = Field(default=None, gt=0)
    safe_zone_passed: bool = False
    faststart_enabled: bool = False
    disclosure_required: bool = False
    license_attributions: list[str] = Field(default_factory=list)
    checks: list[QACheckItem] = Field(default_factory=list)
    evaluated_at: datetime

    @field_validator("artifact_sha256")
    @classmethod
    def _validate_sha(cls, value: str) -> str:
        if not _SHA256_RE.match(value):
            raise ValueError("artifact_sha256 must be a 64-character hex digest")
        return value.lower()


class ConfirmationTicket(BaseModel):
    """Single-use owner approval ticket required by vi-publisher (VSEC-35, VSEC-38)."""

    model_config = ConfigDict(extra="forbid")

    ticket_id: str = Field(min_length=1)
    episode_id: str = Field(min_length=1)
    platform: Platform
    artifact_sha256: str = Field(min_length=64, max_length=64)
    privacy_status: Literal["private", "unlisted", "public", "scheduled"] = "private"
    approved_by: str = Field(min_length=1)
    created_at: datetime
    expires_at: datetime
    consumed: bool = False
    consumed_at: datetime | None = None
    signature: str = Field(min_length=1)

    @field_validator("artifact_sha256")
    @classmethod
    def _validate_sha(cls, value: str) -> str:
        if not _SHA256_RE.match(value):
            raise ValueError("artifact_sha256 must be a 64-character hex digest")
        return value.lower()

    @model_validator(mode="after")
    def _validate_expiry(self) -> ConfirmationTicket:
        if self.expires_at <= self.created_at:
            raise ValueError("expires_at must be strictly after created_at")
        return self


class PublishOutboxEntry(BaseModel):
    """Durable outbox row enforcing idempotency and tamper-sealed upload metadata."""

    model_config = ConfigDict(extra="forbid")

    outbox_id: str = Field(min_length=1)
    episode_id: str = Field(min_length=1)
    platform: Platform
    artifact_path: str = Field(min_length=1)
    artifact_sha256: str = Field(min_length=64, max_length=64)
    idempotency_key: str = ""
    status: PublishStatus = PublishStatus.AWAITING_APPROVAL
    ticket_id: str | None = None
    scheduled_for: datetime | None = None
    jitter_applied_minutes: int = 0
    contains_synthetic_media: bool = False
    title: str = Field(min_length=1)
    description: str = ""
    tags: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

    @field_validator("artifact_sha256")
    @classmethod
    def _validate_sha(cls, value: str) -> str:
        if not _SHA256_RE.match(value):
            raise ValueError("artifact_sha256 must be a 64-character hex digest")
        return value.lower()

    @model_validator(mode="after")
    def _populate_and_verify_idempotency(self) -> PublishOutboxEntry:
        expected = make_idempotency_key(self.episode_id, self.platform, self.artifact_sha256)
        if not self.idempotency_key:
            self.idempotency_key = expected
        elif self.idempotency_key != expected:
            raise ValueError(
                f"idempotency_key mismatch: expected {expected!r}, got {self.idempotency_key!r}"
            )
        return self


class PublishReceipt(BaseModel):
    """Immutable receipt recorded after vi-publisher completes an upload."""

    model_config = ConfigDict(extra="forbid")

    receipt_id: str = Field(min_length=1)
    outbox_id: str = Field(min_length=1)
    episode_id: str = Field(min_length=1)
    platform: Platform
    artifact_sha256: str = Field(min_length=64, max_length=64)
    idempotency_key: str = Field(min_length=1)
    remote_id: str = Field(min_length=1)
    remote_url: str | None = None
    privacy_status: str = Field(min_length=1)
    contains_synthetic_media: bool
    published_at: datetime

    @field_validator("artifact_sha256")
    @classmethod
    def _validate_sha(cls, value: str) -> str:
        if not _SHA256_RE.match(value):
            raise ValueError("artifact_sha256 must be a 64-character hex digest")
        return value.lower()


class OAuthTokenStatus(BaseModel):
    """Expiry tracking state for Google (7d testing) and Meta (60d / refresh day 45) tokens."""

    model_config = ConfigDict(extra="forbid")

    provider: Literal["google_youtube", "meta_instagram"]
    mode: str = "production"
    issued_at: datetime
    expires_at: datetime
    refresh_at_day: int | None = None
    needs_refresh: bool = False
    warning_message: str | None = None
