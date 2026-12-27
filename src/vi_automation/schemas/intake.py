"""Untrusted intake gateway and sanitized story-seed schemas (VSEC-06, VSEC-36)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from vi_automation.schemas.story_spec import FactClaim


class IntakeVerdict(StrEnum):
    """Outcome of running untrusted bytes through vi-intake-parser."""

    CLEAN = "clean"
    FLAGGED = "flagged"
    QUARANTINED = "quarantined"
    REJECTED = "rejected"


class SanitizedDocument(BaseModel):
    """Validated, stripped document emitted by vi-intake-parser (network_mode: none)."""

    model_config = ConfigDict(extra="forbid")

    doc_id: str = Field(min_length=1)
    source_url: str = Field(min_length=1)
    registrable_domain: str = Field(min_length=1)
    mime_type: str = Field(min_length=1)
    sha256: str = Field(min_length=64, max_length=64)
    byte_size: int = Field(ge=0)
    verdict: IntakeVerdict
    clean_text: str = ""
    injection_score: float = Field(default=0.0, ge=0.0, le=1.0)
    pattern_hits: int = Field(default=0, ge=0)
    clamav_status: str = Field(default="clean")
    yara_hits: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
    ingested_at: datetime


class StorySeed(BaseModel):
    """Structured story candidate emitted by the tool-less CaMeL Reader model."""

    model_config = ConfigDict(extra="forbid")

    seed_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    source_doc_id: str = Field(min_length=1)
    registrable_domain: str = Field(min_length=1)
    topic_tags: list[str] = Field(default_factory=list)
    suggested_profile_id: str | None = None
    extracted_claims: list[FactClaim] = Field(default_factory=list)
    created_at: datetime
