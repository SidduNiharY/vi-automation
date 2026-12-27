"""Tests for owner-only Telegram bot (`vi-bot`) and pure `render_*` formatters."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta

from vi_automation.bot import (
    OwnerTelegramBot,
    render_oauth_warning,
    render_preview_card,
    render_queue,
    render_status,
    render_ticket_prompt,
)
from vi_automation.publisher.outbox import verify_ticket_signature
from vi_automation.schemas.publish import (
    OAuthTokenStatus,
    Platform,
    PublishOutboxEntry,
    PublishStatus,
    QACheckItem,
    QAReport,
)

OWNER_CHAT_ID = 88442211
STRANGER_CHAT_ID = 99999999
BOT_SECRET = "telegram-bot-ticket-hmac-secret-key-2026"
SAMPLE_SHA = "c" * 64


def _make_sample_candidate(now: datetime) -> tuple[PublishOutboxEntry, QAReport]:
    entry = PublishOutboxEntry(
        outbox_id="out-ep-bot-01",
        episode_id="ep-bot-01",
        platform=Platform.YOUTUBE_SHORT,
        artifact_path="data/approved-exports/ep-bot-01.mp4",
        artifact_sha256=SAMPLE_SHA,
        status=PublishStatus.AWAITING_APPROVAL,
        contains_synthetic_media=False,
        title="How Per-IP Squid ACLs Stop Lateral Exfiltration",
        created_at=now,
        updated_at=now,
    )
    qa = QAReport(
        episode_id="ep-bot-01",
        artifact_sha256=SAMPLE_SHA,
        passed=True,
        lufs_integrated=-14.0,
        true_peak_dbtp=-1.2,
        duration_s=45.0,
        width=1080,
        height=1920,
        safe_zone_passed=True,
        faststart_enabled=True,
        disclosure_required=False,
        checks=[QACheckItem(layer="L1", name="hyperframes_check", passed=True)],
        evaluated_at=now,
    )
    return entry, qa


def test_non_owner_receives_zero_response_and_zero_state_mutation() -> None:
    now = datetime(2026, 12, 26, 15, 0, tzinfo=UTC)
    bot = OwnerTelegramBot(
        owner_chat_id=OWNER_CHAT_ID,
        signing_secret=BOT_SECRET,
        clock=lambda: now,
    )
    entry, qa = _make_sample_candidate(now)
    bot.register_outbox_candidate(entry, qa)

    for cmd in [
        "/status",
        "/queue",
        "/idea Secret injection attempt",
        "/preview out-ep-bot-01",
        "/approve out-ep-bot-01 scheduled",
        "/reject out-ep-bot-01",
        "/confirm tkt_fake",
    ]:
        assert bot.handle_message(chat_id=STRANGER_CHAT_ID, text=cmd) is None

    assert len(bot.ideas) == 0
    assert len(bot.armed_proposals) == 0
    assert bot.outbox["out-ep-bot-01"].status == PublishStatus.AWAITING_APPROVAL


def test_owner_idea_queue_and_two_step_single_use_ticket_approval_and_reject() -> None:
    now = datetime(2026, 12, 26, 15, 0, tzinfo=UTC)
    bot = OwnerTelegramBot(
        owner_chat_id=OWNER_CHAT_ID,
        signing_secret=BOT_SECRET,
        clock=lambda: now,
    )
    entry, qa = _make_sample_candidate(now)
    bot.register_outbox_candidate(entry, qa)

    # /idea submission strips invisible chars and records idea
    idea_reply = bot.handle_message(
        chat_id=OWNER_CHAT_ID,
        text="/idea Why\u200b NVENC allocates a CUDA context on Linux",
    )
    assert idea_reply is not None
    assert "Queued owner idea" in idea_reply
    assert len(bot.ideas) == 1
    assert "\u200b" not in bot.ideas[0].sanitized_topic

    # Step 1: /approve <outbox_id> scheduled
    step1_reply = bot.handle_message(
        chat_id=OWNER_CHAT_ID,
        text="/approve out-ep-bot-01 scheduled",
    )
    assert step1_reply is not None
    assert "Single-Use Confirmation Ticket Armed (Step 1 of 2)" in step1_reply
    match = re.search(r"Ticket ID: (tkt_[0-9a-f]+)", step1_reply)
    assert match is not None
    ticket_id = match.group(1)

    # Outbox is NOT approved until Step 2 /confirm
    assert bot.outbox["out-ep-bot-01"].status == PublishStatus.AWAITING_APPROVAL

    # Step 2: /confirm <ticket_id>
    step2_reply = bot.handle_message(
        chat_id=OWNER_CHAT_ID,
        text=f"/confirm {ticket_id}",
    )
    assert step2_reply is not None
    assert (
        f"Approved ep-bot-01 (scheduled) with signed single-use ticket {ticket_id}" in step2_reply
    )
    assert bot.outbox["out-ep-bot-01"].status == PublishStatus.APPROVED

    signed_ticket = bot.minted_tickets[ticket_id]
    assert verify_ticket_signature(signed_ticket, signing_secret=BOT_SECRET) is True

    # Replay of the same single-use ticket is rejected
    replay_reply = bot.handle_message(
        chat_id=OWNER_CHAT_ID,
        text=f"/confirm {ticket_id}",
    )
    assert replay_reply == f"Rejected: single-use ticket {ticket_id} was already consumed."

    # Also test two-step /reject flow
    reject_step1 = bot.handle_message(chat_id=OWNER_CHAT_ID, text="/reject out-ep-bot-01")
    assert reject_step1 is not None
    rej_id = re.search(r"Ticket ID: (tkt_[0-9a-f]+)", reject_step1).group(1)  # type: ignore[union-attr]
    reject_step2 = bot.handle_message(chat_id=OWNER_CHAT_ID, text=f"/confirm {rej_id}")
    assert reject_step2 == f"Rejected episode ep-bot-01 (ticket {rej_id} consumed)."
    assert bot.outbox["out-ep-bot-01"].status == PublishStatus.REJECTED


def test_pure_render_functions_exact_pinned_formatting() -> None:
    now = datetime(2026, 12, 26, 15, 0, tzinfo=UTC)
    entry, qa = _make_sample_candidate(now)

    assert render_status(
        tier="free_local",
        allow_cloud_ai=False,
        in_gpu_blackout=True,
        free_disk_gb=22.4,
        queued_count=2,
    ) == (
        "V&I Automation Status\n"
        "- Tier: free_local | Cloud AI: OFF (Tier 1 $0)\n"
        "- TUF GPU: BLACKOUT ACTIVE\n"
        "- NVMe Free: 22.4 GB (HARD STOP (<25 GB))\n"
        "- Outbox Queue: 2 awaiting action"
    )

    assert render_queue([]) == "Outbox Queue (0)\n- No episodes awaiting approval."
    queue_txt = render_queue([entry])
    assert "Outbox Queue (1)" in queue_txt
    assert f"[sha256:{SAMPLE_SHA[:12]}]" in queue_txt

    preview_txt = render_preview_card(entry=entry, qa=qa)
    assert "5-Layer QA: PASS | Safe-Zone: PASS | Faststart: YES" in preview_txt
    assert "-14.0 LUFS / -1.2 dBTP" in preview_txt

    prompt_txt = render_ticket_prompt(
        ticket_id="tkt_abc123",
        episode_id="ep-bot-01",
        platform=Platform.YOUTUBE_SHORT,
        action="approve_draft",
        artifact_sha256=SAMPLE_SHA,
        expires_at=now + timedelta(hours=1),
    )
    assert "Expires UTC: 2026-12-26T16:00:00Z" in prompt_txt

    oauth_txt = render_oauth_warning(
        OAuthTokenStatus(
            provider="meta_instagram",
            mode="long_lived_60d",
            issued_at=now - timedelta(days=46),
            expires_at=now + timedelta(days=14),
            needs_refresh=True,
            warning_message="Day 46 >= Day 45 auto-refresh threshold.",
        )
    )
    assert "OAuth Token Monitor [ACTION REQUIRED]" in oauth_txt
    assert "Day 46 >= Day 45" in oauth_txt
