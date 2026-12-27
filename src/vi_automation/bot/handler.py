"""Owner-only Telegram command & two-step publish ticket handler (VSEC-22, VSEC-35)."""

from __future__ import annotations

import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

from vi_automation.bot.render import (
    render_preview_card,
    render_queue,
    render_status,
    render_ticket_prompt,
)
from vi_automation.publisher.outbox import sign_confirmation_ticket
from vi_automation.schemas.publish import (
    ConfirmationTicket,
    PublishOutboxEntry,
    PublishStatus,
    QAReport,
)
from vi_automation.security.text import sanitize_text

TicketProposalAction = Literal["approve_draft", "approve_scheduled", "reject"]


@dataclass(frozen=True, slots=True)
class IdeaSubmission:
    """Sanitized editorial topic/URL submitted by the owner via `/idea`."""

    idea_id: str
    raw_input: str
    sanitized_topic: str
    submitted_by_chat_id: int
    submitted_at: datetime


@dataclass(frozen=True, slots=True)
class BotStateSnapshot:
    """Read-only operational telemetry rendered by `/status`."""

    tier: str = "free_local"
    allow_cloud_ai: bool = False
    in_gpu_blackout: bool = False
    free_disk_gb: float = 120.0


@dataclass(slots=True)
class ArmedTicketProposal:
    """Pending Step-1 single-use confirmation ticket awaiting Step-2 `/confirm`."""

    ticket_id: str
    outbox_id: str
    episode_id: str
    action: TicketProposalAction
    artifact_sha256: str
    created_at: datetime
    expires_at: datetime
    consumed: bool = False


class OwnerTelegramBot:
    """Strictly owner-gated Telegram handler (`VI_TELEGRAM_OWNER_CHAT_ID`, VSEC-22).

    Non-owner `chat_id` messages ALWAYS return `None` (zero reply, zero state mutation)
    so strangers cannot probe bot existence, queue state, or ticket endpoints.
    """

    def __init__(
        self,
        *,
        owner_chat_id: int,
        signing_secret: str,
        owner_actor: str = "telegram-owner",
        ticket_ttl: timedelta = timedelta(hours=24),
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if owner_chat_id <= 0:
            raise ValueError("VI_TELEGRAM_OWNER_CHAT_ID must be a positive integer.")
        if len(signing_secret.strip()) < 16:
            raise ValueError("Ticket signing_secret must be at least 16 characters.")
        self.owner_chat_id = owner_chat_id
        self._signing_secret = signing_secret
        self.owner_actor = owner_actor
        self.ticket_ttl = ticket_ttl
        self._clock = clock or (lambda: datetime.now(UTC))

        self.ideas: list[IdeaSubmission] = []
        self.outbox: dict[str, PublishOutboxEntry] = {}
        self.qa_reports: dict[str, QAReport] = {}
        self.armed_proposals: dict[str, ArmedTicketProposal] = {}
        self.minted_tickets: dict[str, ConfirmationTicket] = {}
        self.state = BotStateSnapshot()

    def register_outbox_candidate(
        self,
        entry: PublishOutboxEntry,
        qa_report: QAReport,
    ) -> None:
        """Register a QA-passed outbox entry for `/queue`, `/preview`, and approval."""
        self.outbox[entry.outbox_id] = entry
        self.qa_reports[entry.outbox_id] = qa_report

    def is_owner(self, chat_id: int) -> bool:
        """VSEC-22 strict owner identity check."""
        return chat_id == self.owner_chat_id

    def handle_message(self, *, chat_id: int, text: str) -> str | None:
        """Process a Telegram command; returns `None` (zero response) for non-owners."""
        if not self.is_owner(chat_id):
            return None

        stripped = text.strip()
        if not stripped:
            return (
                "Empty command. Available: /idea, /status, /queue, "
                "/preview, /approve, /reject, /confirm"
            )

        parts = stripped.split(maxsplit=2)
        cmd = parts[0].split("@", 1)[0].lower()

        if cmd == "/status":
            pending = sum(
                1 for e in self.outbox.values() if e.status == PublishStatus.AWAITING_APPROVAL
            )
            return render_status(
                tier=self.state.tier,
                allow_cloud_ai=self.state.allow_cloud_ai,
                in_gpu_blackout=self.state.in_gpu_blackout,
                free_disk_gb=self.state.free_disk_gb,
                queued_count=pending,
            )

        if cmd == "/queue":
            entries = list(self.outbox.values())
            return render_queue(entries)

        if cmd == "/idea":
            raw_topic = stripped[len(parts[0]) :].strip()
            if not raw_topic:
                return "Usage: /idea <topic or primary source URL>"
            sanitized = sanitize_text(raw_topic).strip()
            if not sanitized:
                return "Rejected empty idea after control-character sanitization."
            now = self._clock().astimezone(UTC)
            idea = IdeaSubmission(
                idea_id=f"idea-{secrets.token_hex(6)}",
                raw_input=raw_topic,
                sanitized_topic=sanitized,
                submitted_by_chat_id=chat_id,
                submitted_at=now,
            )
            self.ideas.append(idea)
            return f"Queued owner idea {idea.idea_id}: {idea.sanitized_topic}"

        if cmd == "/preview":
            target_id = parts[1].strip() if len(parts) >= 2 else self._first_pending_outbox_id()
            if not target_id or target_id not in self.outbox:
                return "No matching outbox episode found for /preview."
            entry = self.outbox[target_id]
            qa = self.qa_reports.get(target_id)
            if qa is None:
                return f"Outbox {target_id} is missing its 5-layer QA report."
            return render_preview_card(entry=entry, qa=qa)

        if cmd == "/approve":
            if len(parts) < 2:
                return "Usage: /approve <outbox_id> [draft|scheduled]"
            outbox_id = parts[1].strip()
            mode_arg = parts[2].strip().lower() if len(parts) >= 3 else "draft"
            action: TicketProposalAction = (
                "approve_scheduled" if mode_arg == "scheduled" else "approve_draft"
            )
            return self.arm_ticket(chat_id=chat_id, outbox_id=outbox_id, action=action)

        if cmd == "/reject":
            if len(parts) < 2:
                return "Usage: /reject <outbox_id>"
            return self.arm_ticket(chat_id=chat_id, outbox_id=parts[1].strip(), action="reject")

        if cmd == "/confirm":
            if len(parts) < 2:
                return "Usage: /confirm <ticket_id>"
            return self.confirm_ticket(chat_id=chat_id, ticket_id=parts[1].strip())

        if cmd == "/cancel":
            if len(parts) < 2:
                return "Usage: /cancel <ticket_id>"
            return self.cancel_ticket(chat_id=chat_id, ticket_id=parts[1].strip())

        return f"Unknown command: {cmd}"

    def arm_ticket(
        self,
        *,
        chat_id: int,
        outbox_id: str,
        action: TicketProposalAction,
    ) -> str | None:
        """Step 1 of two-step confirmation: mint an armed single-use proposal (VSEC-35)."""
        if not self.is_owner(chat_id):
            return None

        entry = self.outbox.get(outbox_id)
        if entry is None:
            return f"Unknown outbox_id: {outbox_id}"
        qa = self.qa_reports.get(outbox_id)
        if action != "reject" and (qa is None or not qa.passed):
            return f"Cannot approve {outbox_id}: 5-layer QA report has not passed."

        now = self._clock().astimezone(UTC)
        expires_at = now + self.ticket_ttl
        ticket_id = f"tkt_{secrets.token_hex(12)}"
        proposal = ArmedTicketProposal(
            ticket_id=ticket_id,
            outbox_id=entry.outbox_id,
            episode_id=entry.episode_id,
            action=action,
            artifact_sha256=entry.artifact_sha256,
            created_at=now,
            expires_at=expires_at,
        )
        self.armed_proposals[ticket_id] = proposal
        return render_ticket_prompt(
            ticket_id=ticket_id,
            episode_id=entry.episode_id,
            platform=entry.platform,
            action=action,
            artifact_sha256=entry.artifact_sha256,
            expires_at=expires_at,
        )

    def confirm_ticket(self, *, chat_id: int, ticket_id: str) -> str | None:
        """Step 2 of two-step confirmation: consume armed proposal and sign ticket."""
        if not self.is_owner(chat_id):
            return None

        proposal = self.armed_proposals.get(ticket_id)
        if proposal is None:
            return f"Rejected: unknown ticket {ticket_id}."
        if proposal.consumed:
            return f"Rejected: single-use ticket {ticket_id} was already consumed."

        now = self._clock().astimezone(UTC)
        if now >= proposal.expires_at.astimezone(UTC):
            return f"Rejected: ticket {ticket_id} expired."

        entry = self.outbox.get(proposal.outbox_id)
        if entry is None:
            return f"Rejected: outbox {proposal.outbox_id} missing."
        if entry.artifact_sha256 != proposal.artifact_sha256:
            return "CRITICAL VSEC-38: Outbox artifact SHA-256 changed after Step 1; aborted."

        proposal.consumed = True

        if proposal.action == "reject":
            self.outbox[entry.outbox_id] = entry.model_copy(
                update={"status": PublishStatus.REJECTED, "updated_at": now}
            )
            return f"Rejected episode {entry.episode_id} (ticket {ticket_id} consumed)."

        privacy: Literal["private", "scheduled"] = (
            "scheduled" if proposal.action == "approve_scheduled" else "private"
        )
        sig = sign_confirmation_ticket(
            signing_secret=self._signing_secret,
            ticket_id=ticket_id,
            episode_id=entry.episode_id,
            platform=entry.platform,
            artifact_sha256=entry.artifact_sha256,
            privacy_status=privacy,
            approved_by=self.owner_actor,
            expires_at=proposal.expires_at,
        )
        signed_ticket = ConfirmationTicket(
            ticket_id=ticket_id,
            episode_id=entry.episode_id,
            platform=entry.platform,
            artifact_sha256=entry.artifact_sha256,
            privacy_status=privacy,
            approved_by=self.owner_actor,
            created_at=proposal.created_at,
            expires_at=proposal.expires_at,
            consumed=False,
            signature=sig,
        )
        self.minted_tickets[ticket_id] = signed_ticket
        self.outbox[entry.outbox_id] = entry.model_copy(
            update={
                "status": PublishStatus.APPROVED,
                "ticket_id": ticket_id,
                "updated_at": now,
            }
        )
        return (
            f"Approved {entry.episode_id} ({privacy}) with signed single-use ticket "
            f"{ticket_id} [sha256:{entry.artifact_sha256[:12]}]."
        )

    def cancel_ticket(self, *, chat_id: int, ticket_id: str) -> str | None:
        """Cancel an armed Step-1 ticket so it can never be redeemed."""
        if not self.is_owner(chat_id):
            return None
        proposal = self.armed_proposals.get(ticket_id)
        if proposal is None:
            return f"Unknown ticket {ticket_id}."
        proposal.consumed = True
        return f"Cancelled single-use ticket {ticket_id}."

    def _first_pending_outbox_id(self) -> str | None:
        for outbox_id, entry in self.outbox.items():
            if entry.status == PublishStatus.AWAITING_APPROVAL:
                return outbox_id
        return next(iter(self.outbox), None)
