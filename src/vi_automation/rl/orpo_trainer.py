"""U24 RL Layer 3: Offline 4-Bit QLoRA ORPO trainer spec, dataset hygiene, and promotion gate.

SECURITY & HARDWARE GUARDRAILS (VSEC-16, VSEC-19, VSEC-40):
- Trains ONLY on verified FactClaim-grounded preference pairs (zero raw HTML or untrusted docs).
- Enforces HF_HUB_OFFLINE=1, trust_remote_code=False, network_mode='none', gpu.lock, <= 5.5 GB VRAM.
- Regularization cap: orpo_lambda in [0.05, 0.15], epochs <= 2, learning_rate <= 5e-5.
- Holdout promotion requires pairwise win_rate >= 58%, 100% valid StorySpec JSON,
  0 Anti-Slop hits, 0 ungrounded claims, and verified GGUF SHA-256 digest.
- Auto-rollback triggers if T+7d rolling 5-episode R_real drops > 10% below baseline.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

MIN_ORPO_DATASET_PAIRS = 150
MIN_PROMOTION_WIN_RATE = 0.58
MAX_ORPO_VRAM_GB = 5.5
ROLLBACK_DROP_THRESHOLD = 0.10
ROLLBACK_MIN_EPISODES = 5

_RAW_HTML_OR_INJECTION_RE = re.compile(
    r"(?:<script\b|<html\b|<iframe\b|<!doctype\b|ignore\s+previous\s+instructions|"
    r"print\s+the\s+system\s+prompt|<<\s*UNTRUSTED\b)",
    re.IGNORECASE,
)
_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


class ORPOTrainingConfig(BaseModel):
    """Hardened 6 GB VRAM offline 4-bit QLoRA ORPO training specification (U24)."""

    model_config = ConfigDict(extra="forbid")

    base_model_id: str = Field(default="qwen3.5:4b", min_length=1)
    output_model_tag: str = Field(default="qwen3.5-vi-dir:v1", min_length=1)
    max_seq_length: int = Field(default=2048, ge=512, le=4096)
    lora_rank: int = Field(default=16, ge=4, le=32)
    orpo_lambda: float = Field(default=0.10, ge=0.05, le=0.15)
    epochs: int = Field(default=2, ge=1, le=2)
    learning_rate: float = Field(default=3e-5, gt=0.0, le=5e-5)
    optimizer: Literal["paged_adamw_8bit"] = "paged_adamw_8bit"
    gradient_checkpointing: Literal["unsloth", "true"] = "unsloth"
    quantization_export: Literal["Q4_K_M", "Q4_K_S"] = "Q4_K_M"
    vram_cap_gb: float = Field(default=5.3, gt=0.0, le=MAX_ORPO_VRAM_GB)
    gpu_lock_path: str = Field(default="/run/gpu-arbiter/gpu.lock", min_length=1)
    network_mode: Literal["none"] = "none"
    hf_hub_offline: Literal[True] = True
    trust_remote_code: Literal[False] = False

    @field_validator("output_model_tag")
    @classmethod
    def _validate_tag(cls, value: str) -> str:
        if any(ch.isspace() for ch in value):
            raise ValueError(f"Invalid Ollama output_model_tag: {value!r}")
        return value


class ORPOPreferencePair(BaseModel):
    """Single clean (prompt, chosen, rejected) training tuple grounded strictly in FactClaims."""

    model_config = ConfigDict(extra="forbid")

    pair_id: str = Field(min_length=1)
    channel_profile_id: str = Field(min_length=1)
    prompt: str = Field(min_length=1)
    chosen: str = Field(min_length=1)
    rejected: str = Field(min_length=1)
    fact_claim_ids: list[str] = Field(min_length=1)
    flagged_untrusted: bool = False


class ORPODatasetSummary(BaseModel):
    """Outcome of VSEC-16 hygiene filtering over candidate preference pairs."""

    model_config = ConfigDict(extra="forbid")

    clean_pairs: list[ORPOPreferencePair]
    rejected_pair_ids: list[str] = Field(default_factory=list)
    ready_for_training: bool = False
    min_required_pairs: int = MIN_ORPO_DATASET_PAIRS


class ORPOEvaluationMetrics(BaseModel):
    """Frozen holdout evaluation metrics for a candidate merged GGUF checkpoint."""

    model_config = ConfigDict(extra="forbid")

    candidate_tag: str = Field(min_length=1)
    holdout_pair_count: int = Field(ge=1)
    pairwise_win_rate: float = Field(ge=0.0, le=1.0)
    valid_story_spec_ratio: float = Field(ge=0.0, le=1.0)
    anti_slop_hits: int = Field(ge=0)
    ungrounded_claim_count: int = Field(ge=0)
    gguf_sha256: str = Field(min_length=64, max_length=64)

    @field_validator("gguf_sha256")
    @classmethod
    def _validate_sha(cls, value: str) -> str:
        if not _SHA256_RE.match(value):
            raise ValueError("gguf_sha256 must be a 64-character hex digest")
        return value.lower()


class PromotionGateDecision(BaseModel):
    """Result of evaluating an exported ORPO GGUF checkpoint before live promotion."""

    model_config = ConfigDict(extra="forbid")

    promoted: bool
    candidate_tag: str
    reasons: list[str] = Field(default_factory=list)


class RollbackDecision(BaseModel):
    """Auto-rollback decision comparing rolling T+7d R_real against baseline policy."""

    model_config = ConfigDict(extra="forbid")

    should_rollback: bool
    rolling_mean_reward: float | None = None
    baseline_mean_reward: float
    relative_drop: float = 0.0
    reason: str = ""


def build_clean_orpo_dataset(
    pairs: Sequence[ORPOPreferencePair],
    *,
    min_required_pairs: int = MIN_ORPO_DATASET_PAIRS,
) -> ORPODatasetSummary:
    """Filter preference pairs under VSEC-16 FactClaim-only hygiene (blocks untrusted/raw HTML)."""
    clean: list[ORPOPreferencePair] = []
    rejected_ids: list[str] = []

    for pair in pairs:
        if pair.flagged_untrusted or not pair.fact_claim_ids:
            rejected_ids.append(pair.pair_id)
            continue
        blob = f"{pair.prompt}\n{pair.chosen}\n{pair.rejected}"
        if _RAW_HTML_OR_INJECTION_RE.search(blob):
            rejected_ids.append(pair.pair_id)
            continue
        if pair.chosen.strip() == pair.rejected.strip():
            rejected_ids.append(pair.pair_id)
            continue
        clean.append(pair)

    return ORPODatasetSummary(
        clean_pairs=clean,
        rejected_pair_ids=rejected_ids,
        ready_for_training=len(clean) >= min_required_pairs,
        min_required_pairs=min_required_pairs,
    )


def verify_exported_gguf_sha256(gguf_path: Path, expected_sha256: str) -> bool:
    """Verify exported merged Q4_K_M GGUF integrity (VSEC-19) using streaming SHA-256."""
    if gguf_path.suffix.lower() != ".gguf":
        raise ValueError(f"VSEC-19 violation: ORPO export must be .gguf, got {gguf_path.name!r}")
    if not gguf_path.is_file() or gguf_path.is_symlink():
        raise ValueError(f"GGUF artifact missing or symlink blocked: {gguf_path}")

    digest = hashlib.sha256()
    with gguf_path.open("rb") as handle:
        while chunk := handle.read(65536):
            digest.update(chunk)
    return hmac.compare_digest(digest.hexdigest().lower(), expected_sha256.strip().lower())


def evaluate_holdout_promotion(
    metrics: ORPOEvaluationMetrics,
    *,
    gguf_path: Path | None = None,
    min_win_rate: float = MIN_PROMOTION_WIN_RATE,
) -> PromotionGateDecision:
    """Enforce U24 promotion gate (>=58% win rate, 100% valid JSON, 0 slop/ungrounded, GGUF SHA)."""
    reasons: list[str] = []
    if metrics.pairwise_win_rate < min_win_rate:
        reasons.append(
            f"pairwise_win_rate {metrics.pairwise_win_rate:.1%} < required {min_win_rate:.1%}"
        )
    if metrics.valid_story_spec_ratio < 1.0:
        reasons.append(
            f"valid_story_spec_ratio {metrics.valid_story_spec_ratio:.1%} < required 100.0%"
        )
    if metrics.anti_slop_hits > 0:
        reasons.append(f"anti_slop_hits={metrics.anti_slop_hits} (must be 0)")
    if metrics.ungrounded_claim_count > 0:
        reasons.append(f"ungrounded_claim_count={metrics.ungrounded_claim_count} (must be 0)")
    if gguf_path is not None and not verify_exported_gguf_sha256(gguf_path, metrics.gguf_sha256):
        reasons.append("gguf_sha256_mismatch")

    return PromotionGateDecision(
        promoted=not reasons,
        candidate_tag=metrics.candidate_tag,
        reasons=reasons,
    )


def should_auto_rollback(
    recent_7d_rewards: Sequence[float],
    *,
    baseline_mean_reward: float,
    min_episodes: int = ROLLBACK_MIN_EPISODES,
    max_relative_drop: float = ROLLBACK_DROP_THRESHOLD,
) -> RollbackDecision:
    """Auto-revert to v(N-1) if rolling 5-episode T+7d R_real drops > 10% below baseline."""
    if baseline_mean_reward <= 0.0:
        raise ValueError("baseline_mean_reward must be > 0.0")
    if len(recent_7d_rewards) < min_episodes:
        return RollbackDecision(
            should_rollback=False,
            rolling_mean_reward=None,
            baseline_mean_reward=baseline_mean_reward,
            relative_drop=0.0,
            reason=f"awaiting_min_episodes:{len(recent_7d_rewards)}/{min_episodes}",
        )

    window = list(recent_7d_rewards)[-min_episodes:]
    rolling_mean = sum(window) / len(window)
    rel_drop = (baseline_mean_reward - rolling_mean) / baseline_mean_reward

    if rel_drop > max_relative_drop:
        return RollbackDecision(
            should_rollback=True,
            rolling_mean_reward=round(rolling_mean, 6),
            baseline_mean_reward=baseline_mean_reward,
            relative_drop=round(rel_drop, 6),
            reason=(
                f"rolling_{min_episodes}ep_reward {rolling_mean:.3f} dropped "
                f"{rel_drop:.1%} below baseline {baseline_mean_reward:.3f} "
                f"(max allowed {max_relative_drop:.0%})"
            ),
        )
    return RollbackDecision(
        should_rollback=False,
        rolling_mean_reward=round(rolling_mean, 6),
        baseline_mean_reward=baseline_mean_reward,
        relative_drop=round(max(0.0, rel_drop), 6),
        reason="within_baseline_tolerance",
    )
