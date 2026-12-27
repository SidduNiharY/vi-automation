"""Pure deterministic text formatters for the owner-only Telegram bot (`vi-bot`)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

from vi_automation.schemas.publish import (
    OAuthTokenStatus,
    Platform,
    PublishOutboxEntry,
    QAReport,
)


def render_status(
    *,
    tier: str,
    allow_cloud_ai: bool,
    in_gpu_blackout: bool,
    free_disk_gb: float,
    queued_count: int,
) -> str:
    """Render concise deterministic pipeline & TUF coexistence status summary."""
    cloud_label = "ENABLED (Tier 2)" if allow_cloud_ai else "OFF (Tier 1 $0)"
    gpu_label = "BLACKOUT ACTIVE" if in_gpu_blackout else "READY (CPU-first / NVML-gated)"
    disk_flag = "HARD STOP (<25 GB)" if free_disk_gb < 25.0 else "HEALTHY"
    return "\n".join(
        [
            "V&I Automation Status",
            f"- Tier: {tier} | Cloud AI: {cloud_label}",
            f"- TUF GPU: {gpu_label}",
            f"- NVMe Free: {free_disk_gb:.1f} GB ({disk_flag})",
            f"- Outbox Queue: {queued_count} awaiting action",
        ]
    )


def render_queue(entries: Sequence[PublishOutboxEntry]) -> str:
    """Render pending outbox entries awaiting owner single-use ticket confirmation."""
    if not entries:
        return "Outbox Queue (0)\n- No episodes awaiting approval."

    lines = [f"Outbox Queue ({len(entries)})"]
    for idx, entry in enumerate(entries, start=1):
        lines.append(
            f"{idx}. [{entry.status.value}] {entry.episode_id} ({entry.platform.value}) "
            f"- {entry.title} [sha256:{entry.artifact_sha256[:12]}]"
        )
    return "\n".join(lines)


def render_preview_card(*, entry: PublishOutboxEntry, qa: QAReport) -> str:
    """Render QA, disclosure, loudness, and SHA-256 tamper seal summary for an episode."""
    qa_verdict = "PASS" if qa.passed else "FAIL"
    lufs_str = f"{qa.lufs_integrated:.1f} LUFS" if qa.lufs_integrated is not None else "n/a"
    tp_str = f"{qa.true_peak_dbtp:.1f} dBTP" if qa.true_peak_dbtp is not None else "n/a"
    res_str = f"{qa.width}x{qa.height}" if qa.width and qa.height else "n/a"
    synth_str = "YES" if (entry.contains_synthetic_media or qa.disclosure_required) else "NO"
    return "\n".join(
        [
            f"Preview: {entry.title}",
            f"- Episode: {entry.episode_id} | Outbox: {entry.outbox_id}",
            f"- Platform: {entry.platform.value} | Resolution: {res_str}",
            f"- 5-Layer QA: {qa_verdict} | Safe-Zone: {'PASS' if qa.safe_zone_passed else 'FAIL'} "
            f"| Faststart: {'YES' if qa.faststart_enabled else 'NO'}",
            f"- Audio Mastering: {lufs_str} / {tp_str}",
            f"- Synthetic Disclosure Required: {synth_str}",
            f"- Artifact SHA-256: {entry.artifact_sha256}",
        ]
    )


def render_ticket_prompt(
    *,
    ticket_id: str,
    episode_id: str,
    platform: Platform,
    action: str,
    artifact_sha256: str,
    expires_at: datetime,
) -> str:
    """Render Step-1 armed single-use confirmation ticket prompt requiring Step-2 confirm."""
    exp_iso = expires_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    return "\n".join(
        [
            "Single-Use Confirmation Ticket Armed (Step 1 of 2)",
            f"- Ticket ID: {ticket_id}",
            f"- Episode: {episode_id} ({platform.value})",
            f"- Action: {action}",
            f"- Bound SHA-256: {artifact_sha256}",
            f"- Expires UTC: {exp_iso}",
            f"Reply `/confirm {ticket_id}` to execute or `/cancel {ticket_id}` to abort.",
        ]
    )


def render_oauth_warning(status: OAuthTokenStatus) -> str:
    """Render G2 OAuth refresh/expiry alert for Google YouTube or Meta Instagram."""
    exp_iso = status.expires_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    state_label = "ACTION REQUIRED" if status.needs_refresh else "OK"
    detail = status.warning_message or "Token healthy."
    return "\n".join(
        [
            f"OAuth Token Monitor [{state_label}]",
            f"- Provider: {status.provider} (mode={status.mode})",
            f"- Expires UTC: {exp_iso}",
            f"- Detail: {detail}",
        ]
    )
