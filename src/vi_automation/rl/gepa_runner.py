"""U23 Reflective Prompt Evolution (DSPy GEPA / autoresearch) with Pareto frontier selection."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field


class DirectorPromptPolicy(BaseModel):
    """Versioned Pass 1-5 prompt policy persisted in config/director_prompts.yaml."""

    model_config = ConfigDict(extra="forbid")

    policy_version: str = Field(min_length=1)
    updated_at: str = Field(min_length=1)
    pass1_outline_rules: list[str] = Field(min_length=1)
    pass2_hook_rules: list[str] = Field(min_length=1)
    pass3_copywriter_rules: list[str] = Field(min_length=1)
    pass4_critic_rules: list[str] = Field(min_length=1)
    pass5_visual_rules: list[str] = Field(min_length=1)


class PromptCandidateScore(BaseModel):
    """Holdout evaluation scorecard for one evolved DirectorPromptPolicy candidate."""

    model_config = ConfigDict(extra="forbid")

    policy_version: str = Field(min_length=1)
    preference_accuracy: float = Field(ge=0.0, le=1.0)
    hook_quality_score: float = Field(ge=0.0, le=1.0)
    anti_slop_violations: int = Field(default=0, ge=0)
    schema_regressions: int = Field(default=0, ge=0)

    @property
    def is_compliant(self) -> bool:
        return self.anti_slop_violations == 0 and self.schema_regressions == 0


class GEPAEvolutionOutcome(BaseModel):
    """Autoresearch keep/revert decision from one GEPA reflective evolution round."""

    model_config = ConfigDict(extra="forbid")

    baseline_version: str
    selected_version: str
    decision: Literal["keep", "revert"]
    baseline_score: PromptCandidateScore
    selected_score: PromptCandidateScore
    pareto_versions: list[str] = Field(default_factory=list)
    applied_mutation_summary: str = ""


def load_director_prompts(path: Path) -> DirectorPromptPolicy:
    """Load and strictly validate config/director_prompts.yaml."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Director prompts file {path} must contain a YAML mapping")
    return DirectorPromptPolicy.model_validate(raw)


def save_director_prompts(policy: DirectorPromptPolicy, path: Path) -> Path:
    """Serialize a validated DirectorPromptPolicy deterministically to YAML."""
    path.parent.mkdir(parents=True, exist_ok=True)
    rendered = yaml.safe_dump(policy.model_dump(mode="json"), sort_keys=False, width=100)
    path.write_text(rendered, encoding="utf-8")
    return path


def _dominates(a: PromptCandidateScore, b: PromptCandidateScore) -> bool:
    """Return True if compliant candidate `a` Pareto-dominates `b` on accuracy & hook quality."""
    better_or_eq = (
        a.preference_accuracy >= b.preference_accuracy
        and a.hook_quality_score >= b.hook_quality_score
    )
    strictly_better = (
        a.preference_accuracy > b.preference_accuracy or a.hook_quality_score > b.hook_quality_score
    )
    return better_or_eq and strictly_better


def pareto_frontier(scores: Sequence[PromptCandidateScore]) -> list[PromptCandidateScore]:
    """Return non-dominated compliant prompt candidates (0 Anti-Slop & 0 schema regressions)."""
    compliant = [s for s in scores if s.is_compliant]
    frontier: list[PromptCandidateScore] = []
    for cand in compliant:
        if not any(_dominates(other, cand) for other in compliant if other is not cand):
            frontier.append(cand)
    frontier.sort(
        key=lambda s: (s.preference_accuracy + s.hook_quality_score, s.preference_accuracy),
        reverse=True,
    )
    return frontier


class GEPAPromptEvolver:
    """Reflective prompt evolution runner enforcing holdout improvement & zero regressions."""

    def __init__(
        self,
        *,
        evaluator: Callable[[DirectorPromptPolicy], PromptCandidateScore],
        min_accuracy_gain: float = 0.01,
    ) -> None:
        self._evaluator = evaluator
        self.min_accuracy_gain = min_accuracy_gain

    def evolve_once(
        self,
        baseline: DirectorPromptPolicy,
        proposed_candidates: Sequence[tuple[DirectorPromptPolicy, str]],
    ) -> tuple[DirectorPromptPolicy, GEPAEvolutionOutcome]:
        """Score baseline + proposed mutations; keep winner ONLY if holdout improves cleanly."""
        baseline_score = self._evaluator(baseline)
        scored_map: dict[str, tuple[DirectorPromptPolicy, PromptCandidateScore, str]] = {
            baseline.policy_version: (baseline, baseline_score, "baseline")
        }

        for candidate, summary in proposed_candidates:
            score = self._evaluator(candidate)
            scored_map[candidate.policy_version] = (candidate, score, summary)

        all_scores = [item[1] for item in scored_map.values()]
        frontier = pareto_frontier(all_scores)
        frontier_versions = [s.policy_version for s in frontier]

        # Pick best compliant non-baseline candidate on Pareto frontier that beats baseline.
        best_candidate: tuple[DirectorPromptPolicy, PromptCandidateScore, str] | None = None
        for score in frontier:
            if score.policy_version == baseline.policy_version:
                continue
            if (
                score.is_compliant
                and score.preference_accuracy
                >= baseline_score.preference_accuracy + self.min_accuracy_gain
                and score.hook_quality_score >= baseline_score.hook_quality_score - 0.02
            ):
                best_candidate = scored_map[score.policy_version]
                break

        if best_candidate is None:
            return baseline, GEPAEvolutionOutcome(
                baseline_version=baseline.policy_version,
                selected_version=baseline.policy_version,
                decision="revert",
                baseline_score=baseline_score,
                selected_score=baseline_score,
                pareto_versions=frontier_versions,
                applied_mutation_summary="reverted: no compliant candidate beat holdout baseline",
            )

        winner_policy, winner_score, summary = best_candidate
        return winner_policy, GEPAEvolutionOutcome(
            baseline_version=baseline.policy_version,
            selected_version=winner_policy.policy_version,
            decision="keep",
            baseline_score=baseline_score,
            selected_score=winner_score,
            pareto_versions=frontier_versions,
            applied_mutation_summary=summary,
        )
