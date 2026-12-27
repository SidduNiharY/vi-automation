"""Tests for intake, publish outbox, QA report, OAuth status, and analytics schemas."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from tests.fakes import FAKE_SHA256
from vi_automation.schemas.analytics import AnalyticsWindow, EpisodeMetricsSnapshot
from vi_automation.schemas.intake import IntakeVerdict, SanitizedDocument
from vi_automation.schemas.publish import (
    ConfirmationTicket,
    Platform,
    PublishOutboxEntry,
    make_idempotency_key,
)


def test_publish_outbox_populates_and_enforces_idempotency_key() -> None:
    now = datetime.now(UTC)
    entry = PublishOutboxEntry(
        outbox_id="out-1",
        episode_id="ep-1",
        platform=Platform.YOUTUBE_SHORT,
        artifact_path="data/approved-exports/ep-1/master.mp4",
        artifact_sha256=FAKE_SHA256,
        title="Test Short",
        created_at=now,
        updated_at=now,
    )
    expected = make_idempotency_key("ep-1", Platform.YOUTUBE_SHORT, FAKE_SHA256)
    assert entry.idempotency_key == expected

    with pytest.raises(ValidationError, match="idempotency_key mismatch"):
        PublishOutboxEntry(
            outbox_id="out-2",
            episode_id="ep-1",
            platform=Platform.YOUTUBE_SHORT,
            artifact_path="data/approved-exports/ep-1/master.mp4",
            artifact_sha256=FAKE_SHA256,
            idempotency_key="wrong-key",
            title="Test Short",
            created_at=now,
            updated_at=now,
        )


def test_confirmation_ticket_requires_future_expiry() -> None:
    now = datetime.now(UTC)
    with pytest.raises(ValidationError, match="strictly after"):
        ConfirmationTicket(
            ticket_id="t1",
            episode_id="ep-1",
            platform=Platform.INSTAGRAM_REEL,
            artifact_sha256=FAKE_SHA256,
            approved_by="owner",
            created_at=now,
            expires_at=now - timedelta(minutes=1),
            signature="sig",
        )


def test_sanitized_document_and_analytics_reject_extra_fields() -> None:
    now = datetime.now(UTC)
    doc = SanitizedDocument(
        doc_id="d1",
        source_url="https://arxiv.org/abs/2501.00001",
        registrable_domain="arxiv.org",
        mime_type="text/html",
        sha256=FAKE_SHA256,
        byte_size=1024,
        verdict=IntakeVerdict.CLEAN,
        ingested_at=now,
    )
    assert doc.verdict == IntakeVerdict.CLEAN

    with pytest.raises(ValidationError):
        EpisodeMetricsSnapshot(
            snapshot_id="s1",
            episode_id="ep-1",
            platform=Platform.INSTAGRAM_REEL,
            window=AnalyticsWindow.T_24H,
            views=100,
            plays=99,  # type: ignore[call-arg]
            captured_at=now,
        )
