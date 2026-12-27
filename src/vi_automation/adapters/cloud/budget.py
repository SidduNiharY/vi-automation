"""Per-episode USD spend ledger and hard budget cap for Tier 2 Cloud AI (Phase 8)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime


class BudgetExceededError(RuntimeError):
    """Raised before a cloud API call when estimated spend exceeds the episode USD cap."""


@dataclass(frozen=True, slots=True)
class SpendRecord:
    """Immutable cloud spend entry recorded per episode and pipeline stage."""

    episode_id: str
    provider: str
    model_id: str
    stage: str
    cost_usd: float
    recorded_at: datetime


class EpisodeBudgetLedger:
    """Tracks per-episode cloud spend and enforces a hard USD ceiling before API execution."""

    def __init__(self, *, max_episode_usd: float = 2.00) -> None:
        if not math.isfinite(max_episode_usd) or max_episode_usd <= 0.0:
            raise ValueError("max_episode_usd must be a positive finite USD amount.")
        self.max_episode_usd = float(max_episode_usd)
        self._records_by_episode: dict[str, list[SpendRecord]] = {}

    def total_spent(self, episode_id: str) -> float:
        return round(
            sum(item.cost_usd for item in self._records_by_episode.get(episode_id, ())),
            6,
        )

    def remaining_budget(self, episode_id: str) -> float:
        return round(max(0.0, self.max_episode_usd - self.total_spent(episode_id)), 6)

    def records_for(self, episode_id: str) -> tuple[SpendRecord, ...]:
        return tuple(self._records_by_episode.get(episode_id, ()))

    def check_and_reserve(
        self,
        episode_id: str,
        *,
        provider: str,
        model_id: str,
        stage: str,
        estimated_cost_usd: float,
    ) -> SpendRecord:
        """Reserve *estimated_cost_usd* or raise `BudgetExceededError` before outbound call."""
        if not episode_id.strip():
            raise ValueError("episode_id must not be empty.")
        if not math.isfinite(estimated_cost_usd) or estimated_cost_usd < 0.0:
            raise ValueError("estimated_cost_usd must be a non-negative finite number.")

        current = self.total_spent(episode_id)
        projected = current + estimated_cost_usd
        if projected > self.max_episode_usd + 1e-9:
            raise BudgetExceededError(
                f"Episode {episode_id!r} Tier 2 cloud budget cap exceeded: "
                f"current=${current:.4f} + requested=${estimated_cost_usd:.4f} "
                f"= ${projected:.4f} > cap=${self.max_episode_usd:.4f} "
                f"(provider={provider}, model={model_id}, stage={stage})."
            )

        record = SpendRecord(
            episode_id=episode_id,
            provider=provider,
            model_id=model_id,
            stage=stage,
            cost_usd=round(estimated_cost_usd, 6),
            recorded_at=datetime.now(UTC),
        )
        self._records_by_episode.setdefault(episode_id, []).append(record)
        return record
