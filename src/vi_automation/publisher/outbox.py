"""Isolated Z3-Pub Outbox Executor (VSEC-35, VSEC-38, G2, G3, G4)."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Protocol

from vi_automation.adapters.protocols import Publisher
from vi_automation.schemas.profile import ChannelProfile, JitterMinutes
from vi_automation.schemas.publish import (
    ConfirmationTicket,
    OAuthTokenStatus,
    Platform,
    PublishOutboxEntry,
    PublishReceipt,
    PublishStatus,
    make_idempotency_key,
)
from vi_automation.security.tamper import TamperMismatchError, verify_publish_seal


class TicketValidationError(PermissionError):
    """Raised when a publish confirmation ticket is missing, expired, reused, or invalid."""


class WarmupCadenceExceededError(RuntimeError):
    """Raised when an upload exceeds the channel profile's warm-up daily/weekly limits (G4)."""


@dataclass(frozen=True, slots=True)
class CriticalTamperAlert:
    """Structured security alert emitted on VSEC-38 MP4 SHA-256 tamper mismatch."""

    episode_id: str
    outbox_id: str
    ticket_id: str
    expected_sha256: str
    detail: str
    detected_at: datetime


def _ticket_canonical_payload(
    *,
    ticket_id: str,
    episode_id: str,
    platform: Platform,
    artifact_sha256: str,
    privacy_status: str,
    approved_by: str,
    expires_at: datetime,
) -> bytes:
    exp_utc = expires_at.astimezone(UTC).isoformat()
    joined = "|".join(
        [
            ticket_id,
            episode_id,
            platform.value,
            artifact_sha256.lower(),
            privacy_status,
            approved_by.strip().lower(),
            exp_utc,
        ]
    )
    return joined.encode("utf-8")


def sign_confirmation_ticket(
    *,
    signing_secret: str,
    ticket_id: str,
    episode_id: str,
    platform: Platform,
    artifact_sha256: str,
    privacy_status: str,
    approved_by: str,
    expires_at: datetime,
) -> str:
    """Sign a single-use confirmation ticket with HMAC-SHA256 (VSEC-35)."""
    if not signing_secret or len(signing_secret.strip()) < 16:
        raise ValueError("Ticket signing_secret must be at least 16 characters.")
    msg = _ticket_canonical_payload(
        ticket_id=ticket_id,
        episode_id=episode_id,
        platform=platform,
        artifact_sha256=artifact_sha256,
        privacy_status=privacy_status,
        approved_by=approved_by,
        expires_at=expires_at,
    )
    return hmac.new(signing_secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def verify_ticket_signature(ticket: ConfirmationTicket, *, signing_secret: str) -> bool:
    """Verify HMAC-SHA256 ticket signature in constant time."""
    if not signing_secret or len(signing_secret.strip()) < 16:
        return False
    expected = sign_confirmation_ticket(
        signing_secret=signing_secret,
        ticket_id=ticket.ticket_id,
        episode_id=ticket.episode_id,
        platform=ticket.platform,
        artifact_sha256=ticket.artifact_sha256,
        privacy_status=ticket.privacy_status,
        approved_by=ticket.approved_by,
        expires_at=ticket.expires_at,
    )
    return hmac.compare_digest(ticket.signature, expected)


class IdempotencyStore(Protocol):
    """Durable store tracking consumed tickets and published idempotency keys (G3)."""

    def get_receipt(self, idempotency_key: str) -> PublishReceipt | None: ...

    def record_receipt(self, receipt: PublishReceipt) -> None: ...

    def is_ticket_consumed(self, ticket_id: str) -> bool: ...

    def mark_ticket_consumed(self, ticket_id: str, consumed_at: datetime) -> None: ...

    def recent_receipts(self, since: datetime) -> list[PublishReceipt]: ...


class InMemoryIdempotencyStore:
    """Deterministic in-memory IdempotencyStore backing offline unit tests and dry runs."""

    def __init__(self) -> None:
        self._receipts: dict[str, PublishReceipt] = {}
        self._consumed_tickets: dict[str, datetime] = {}

    def get_receipt(self, idempotency_key: str) -> PublishReceipt | None:
        return self._receipts.get(idempotency_key)

    def record_receipt(self, receipt: PublishReceipt) -> None:
        self._receipts[receipt.idempotency_key] = receipt

    def is_ticket_consumed(self, ticket_id: str) -> bool:
        return ticket_id in self._consumed_tickets

    def mark_ticket_consumed(self, ticket_id: str, consumed_at: datetime) -> None:
        self._consumed_tickets[ticket_id] = consumed_at

    def recent_receipts(self, since: datetime) -> list[PublishReceipt]:
        since_utc = since.astimezone(UTC)
        return [r for r in self._receipts.values() if r.published_at.astimezone(UTC) >= since_utc]


class WarmupJitterScheduler:
    """Enforces G4 channel warm-up daily/weekly caps and +/- 15..45m schedule jitter."""

    def __init__(
        self,
        *,
        randint_fn: Callable[[int, int], int] | None = None,
    ) -> None:
        self._randint = randint_fn or self._crypto_randint

    @staticmethod
    def _crypto_randint(low: int, high: int) -> int:
        if low == high:
            return low
        span = high - low + 1
        return low + secrets.randbelow(span)

    def compute_jitter_offset_minutes(self, jitter: JitterMinutes) -> int:
        """Compute signed jitter offset in `[-max..-min] U [+min..+max]` minutes."""
        magnitude = self._randint(jitter.min_minutes, jitter.max_minutes)
        sign = -1 if self._randint(0, 1) == 0 else 1
        return sign * magnitude

    def apply_schedule_jitter(
        self,
        target_publish_at: datetime,
        jitter: JitterMinutes,
    ) -> tuple[datetime, int]:
        """Apply randomized jitter minutes to a target publish timestamp."""
        offset_min = self.compute_jitter_offset_minutes(jitter)
        return target_publish_at + timedelta(minutes=offset_min), offset_min

    def enforce_cadence(
        self,
        *,
        profile: ChannelProfile,
        platform: Platform,
        recent_receipts: list[PublishReceipt],
        now: datetime,
    ) -> None:
        """Verify daily and 7-day rolling upload counts stay within profile warm-up limits."""
        if platform == Platform.DRY_RUN_EXPORT:
            return

        now_utc = now.astimezone(UTC)
        day_cutoff = now_utc - timedelta(hours=24)
        week_cutoff = now_utc - timedelta(days=7)

        daily_count = sum(
            1
            for r in recent_receipts
            if r.platform != Platform.DRY_RUN_EXPORT
            and r.published_at.astimezone(UTC) >= day_cutoff
        )
        if daily_count >= profile.warmup_cadence.max_daily_uploads:
            raise WarmupCadenceExceededError(
                f"G4 warm-up cap reached for {profile.profile_id}: "
                f"{daily_count}/{profile.warmup_cadence.max_daily_uploads} uploads in last 24h."
            )

        if platform == Platform.YOUTUBE_LONG:
            long_week = sum(
                1
                for r in recent_receipts
                if r.platform == Platform.YOUTUBE_LONG
                and r.published_at.astimezone(UTC) >= week_cutoff
            )
            if long_week >= profile.warmup_cadence.max_longform_per_week:
                raise WarmupCadenceExceededError(
                    f"G4 warm-up long-form weekly cap reached for {profile.profile_id}: "
                    f"{long_week}/{profile.warmup_cadence.max_longform_per_week} in last 7d."
                )
        else:
            shorts_week = sum(
                1
                for r in recent_receipts
                if r.platform in (Platform.YOUTUBE_SHORT, Platform.INSTAGRAM_REEL)
                and r.published_at.astimezone(UTC) >= week_cutoff
            )
            if shorts_week >= profile.warmup_cadence.max_shorts_per_week:
                raise WarmupCadenceExceededError(
                    f"G4 warm-up shorts/reels weekly cap reached for {profile.profile_id}: "
                    f"{shorts_week}/{profile.warmup_cadence.max_shorts_per_week} in last 7d."
                )


class OAuthTokenMonitor:
    """Monitors Google (7d Testing trap) & Meta (60d / Day-45 auto-refresh) OAuth TTLs (G2)."""

    def __init__(
        self,
        *,
        meta_refresh_day: int = 45,
        telegram_warn_days: int = 10,
        google_warn_hours: int = 48,
    ) -> None:
        self.meta_refresh_day = meta_refresh_day
        self.telegram_warn_days = telegram_warn_days
        self.google_warn_hours = google_warn_hours

    def evaluate(self, token: OAuthTokenStatus, *, now: datetime) -> OAuthTokenStatus:
        """Return updated OAuthTokenStatus with refresh flags and owner warning messages."""
        now_utc = now.astimezone(UTC)
        issued_utc = token.issued_at.astimezone(UTC)
        expires_utc = token.expires_at.astimezone(UTC)

        remaining = expires_utc - now_utc
        elapsed_days = (now_utc - issued_utc).total_seconds() / 86400.0
        remaining_days = remaining.total_seconds() / 86400.0
        remaining_hours = remaining.total_seconds() / 3600.0

        warnings: list[str] = []
        needs_refresh = False

        if remaining.total_seconds() <= 0:
            needs_refresh = True
            warnings.append(f"CRITICAL: {token.provider} OAuth token has EXPIRED.")
        elif token.provider == "google_youtube":
            if token.mode.strip().lower() == "testing":
                warnings.append(
                    "Google OAuth app is in 'Testing' mode (7-day refresh token expiry); "
                    "move to Production verification before unattended TUF deployment."
                )
            if (
                remaining_hours <= self.google_warn_hours
                or remaining_days <= self.telegram_warn_days
            ):
                needs_refresh = True
                warnings.append(
                    f"Google YouTube OAuth token expires in {remaining_days:.1f} days "
                    f"({remaining_hours:.1f}h)."
                )
        elif token.provider == "meta_instagram":
            refresh_day = token.refresh_at_day or self.meta_refresh_day
            if elapsed_days >= refresh_day:
                needs_refresh = True
                warnings.append(
                    f"Meta 60-day token reached Day {elapsed_days:.1f} (>= Day {refresh_day}); "
                    "triggering automatic fb_exchange_token refresh."
                )
            if remaining_days <= self.telegram_warn_days:
                needs_refresh = True
                warnings.append(
                    f"Meta Instagram OAuth token expires in {remaining_days:.1f} days (<= T-10d)."
                )

        return token.model_copy(
            update={
                "needs_refresh": needs_refresh,
                "warning_message": " ".join(warnings) if warnings else None,
            }
        )


class OutboxPublisher:
    """Z3-Pub Outbox Coordinator enforcing idempotency, single-use tickets, and SHA-256 seals.

    Order of operations BEFORE opening any outbound network socket:
    1. Check upload idempotency (`UNIQUE(episode_id, platform, artifact_sha256)`) — return
       existing immutable `PublishReceipt` immediately if already uploaded (zero duplicate post).
    2. Validate single-use `ConfirmationTicket` (signature, owner, platform, episode, TTL, unused).
    3. Verify MP4 SHA-256 tamper seal on disk (`verify_publish_seal`, `O_NOFOLLOW`) — on any
       mismatch, emit `CriticalTamperAlert` and abort BEFORE calling any transport connector!
    4. Enforce `WarmupJitterScheduler` daily/weekly profile cadence caps (`G4`).
    5. Dispatch to the platform `Publisher` connector, mark ticket consumed, and persist receipt.
    """

    def __init__(
        self,
        *,
        connectors: dict[Platform, Publisher],
        store: IdempotencyStore | None = None,
        signing_secret: str | None = None,
        expected_owner: str | None = None,
        scheduler: WarmupJitterScheduler | None = None,
        alert_sink: Callable[[CriticalTamperAlert], None] | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._connectors = dict(connectors)
        self.store = store or InMemoryIdempotencyStore()
        self._signing_secret = signing_secret
        self._expected_owner = expected_owner.strip().lower() if expected_owner else None
        self.scheduler = scheduler or WarmupJitterScheduler()
        self._alert_sink = alert_sink
        self._clock = clock or (lambda: datetime.now(UTC))

    async def execute(
        self,
        *,
        entry: PublishOutboxEntry,
        ticket: ConfirmationTicket,
        artifact_path: Path,
        profile: ChannelProfile | None = None,
    ) -> PublishReceipt:
        """Verify ticket + SHA-256 tamper seal and execute idempotent publish."""
        now = self._clock().astimezone(UTC)

        canonical_key = make_idempotency_key(
            entry.episode_id, entry.platform, entry.artifact_sha256
        )
        existing_receipt = self.store.get_receipt(canonical_key)
        if existing_receipt is not None:
            return existing_receipt

        if entry.status == PublishStatus.REJECTED:
            raise TicketValidationError(
                f"Outbox entry {entry.outbox_id} is REJECTED and cannot be published."
            )

        # 1. Validate single-use owner confirmation ticket (VSEC-35).
        if ticket.consumed or self.store.is_ticket_consumed(ticket.ticket_id):
            raise TicketValidationError(
                f"VSEC-35: Confirmation ticket {ticket.ticket_id!r} was already consumed."
            )
        if now >= ticket.expires_at.astimezone(UTC):
            raise TicketValidationError(
                f"VSEC-35: Confirmation ticket {ticket.ticket_id!r} expired at "
                f"{ticket.expires_at.isoformat()}."
            )
        if ticket.episode_id != entry.episode_id or ticket.platform != entry.platform:
            raise TicketValidationError(
                "VSEC-35: Ticket episode_id or platform does not match outbox entry."
            )
        if self._expected_owner and ticket.approved_by.strip().lower() != self._expected_owner:
            raise TicketValidationError(
                f"VSEC-35: Ticket approver {ticket.approved_by!r} does not match configured owner."
            )
        if self._signing_secret and not verify_ticket_signature(
            ticket, signing_secret=self._signing_secret
        ):
            raise TicketValidationError(
                f"VSEC-35: Invalid HMAC signature on confirmation ticket {ticket.ticket_id!r}."
            )

        # 2. Verify SHA-256 tamper seal on read-only export BEFORE any network call (VSEC-38).
        try:
            verify_publish_seal(
                artifact_path,
                expected_artifact_sha256=entry.artifact_sha256,
                ticket_artifact_sha256=ticket.artifact_sha256,
            )
        except TamperMismatchError as exc:
            alert = CriticalTamperAlert(
                episode_id=entry.episode_id,
                outbox_id=entry.outbox_id,
                ticket_id=ticket.ticket_id,
                expected_sha256=entry.artifact_sha256,
                detail=str(exc),
                detected_at=now,
            )
            if self._alert_sink is not None:
                self._alert_sink(alert)
            raise

        # 3. Enforce channel warm-up cadence limits (G4).
        if profile is not None:
            recent = self.store.recent_receipts(now - timedelta(days=7))
            self.scheduler.enforce_cadence(
                profile=profile,
                platform=entry.platform,
                recent_receipts=recent,
                now=now,
            )

        connector = self._connectors.get(entry.platform)
        if connector is None:
            raise KeyError(f"No Publisher connector registered for platform {entry.platform.value}")

        # 4. Mark single-use ticket consumed and invoke connector.
        self.store.mark_ticket_consumed(ticket.ticket_id, now)
        receipt = await connector.publish(entry, ticket, artifact_path)
        self.store.record_receipt(receipt)
        return receipt
