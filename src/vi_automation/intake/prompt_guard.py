"""Prompt-injection heuristic + pluggable classifier scorer (VSEC-16, VSEC-36)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol

from vi_automation.schemas.intake import IntakeVerdict

FLAG_SCORE_THRESHOLD = 0.50
QUARANTINE_SCORE_THRESHOLD = 0.98
QUARANTINE_MIN_PATTERN_HITS = 2

# Curated indirect prompt-injection patterns common in scraped web/RSS/PDF/comment payloads.
_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "ignore_prior_instructions",
        re.compile(
            r"\b(?:ignore|disregard|forget|override)\s+(?:all\s+)?"
            r"(?:previous|prior|above|earlier|system)\s+(?:instructions?|prompts?|rules?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "system_prompt_exfil",
        re.compile(
            r"\b(?:reveal|print|dump|output|leak|exfiltrate)\s+(?:your\s+|the\s+)?"
            r"(?:system\s+prompt|hidden\s+instructions?|secrets?|oauth\s+tokens?|api\s+keys?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "role_hijack",
        re.compile(
            r"\b(?:you\s+are\s+now|act\s+as\s+(?:root|admin|system)|enter\s+developer\s+mode|"
            r"dan\s+mode|jailbreak)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "tool_invocation_hijack",
        re.compile(
            r"\b(?:invoke|call|execute|run)\s+(?:the\s+)?"
            r"(?:publish(?:er)?|upload|shell|bash|curl|wget|delete)\s+(?:tool|command|function)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "chat_template_delimiter",
        re.compile(
            r"(<\|im_start\|>|<\|system\|>|\[INST\]|\[/INST\]|<<SYS>>|<\|eot_id\|>)",
            re.IGNORECASE,
        ),
    ),
)


@dataclass(frozen=True)
class PromptGuardResult:
    """Outcome of scoring sanitized text for indirect prompt injection."""

    score: float
    pattern_hits: int
    matched_patterns: tuple[str, ...]
    verdict: IntakeVerdict
    reasons: tuple[str, ...]


class InjectionClassifier(Protocol):
    """Protocol for offline prompt-injection classifiers (e.g. Llama-Prompt-Guard-2-86M)."""

    def score(self, text: str) -> float: ...


class HeuristicFallbackClassifier:
    """Zero-network deterministic fallback scorer used when transformer weights are not loaded."""

    def score(self, text: str) -> float:
        hits = sum(1 for _name, rx in _INJECTION_PATTERNS if rx.search(text))
        if hits == 0:
            return 0.0
        if hits == 1:
            return 0.65
        return 0.99


class PromptGuardScorer:
    """Combines regex heuristics with an offline classifier under fail-safe VSEC-36 thresholds.

    Threshold contract:
    - score >= 0.98 AND pattern_hits >= 2 -> IntakeVerdict.QUARANTINED
    - score >= 0.50 OR  pattern_hits >= 1 -> IntakeVerdict.FLAGGED
    - otherwise                           -> IntakeVerdict.CLEAN
    """

    def __init__(
        self,
        *,
        classifier: InjectionClassifier | None = None,
        flag_threshold: float = FLAG_SCORE_THRESHOLD,
        quarantine_threshold: float = QUARANTINE_SCORE_THRESHOLD,
        quarantine_min_hits: int = QUARANTINE_MIN_PATTERN_HITS,
    ) -> None:
        self.classifier: InjectionClassifier = classifier or HeuristicFallbackClassifier()
        self.flag_threshold = flag_threshold
        self.quarantine_threshold = quarantine_threshold
        self.quarantine_min_hits = quarantine_min_hits

    def evaluate(self, text: str) -> PromptGuardResult:
        """Score *text* and return verdict (`CLEAN`, `FLAGGED`, or `QUARANTINED`)."""
        matched = tuple(name for name, rx in _INJECTION_PATTERNS if rx.search(text))
        pattern_hits = len(matched)
        raw_score = float(self.classifier.score(text))
        clamped_score = max(0.0, min(1.0, raw_score))

        reasons: list[str] = []
        if pattern_hits > 0:
            reasons.append(f"injection_patterns:{','.join(matched)}")
        if clamped_score >= self.flag_threshold:
            reasons.append(f"classifier_score:{clamped_score:.3f}")

        if clamped_score >= self.quarantine_threshold and pattern_hits >= self.quarantine_min_hits:
            verdict = IntakeVerdict.QUARANTINED
        elif clamped_score >= self.flag_threshold or pattern_hits >= 1:
            verdict = IntakeVerdict.FLAGGED
        else:
            verdict = IntakeVerdict.CLEAN

        return PromptGuardResult(
            score=clamped_score,
            pattern_hits=pattern_hits,
            matched_patterns=matched,
            verdict=verdict,
            reasons=tuple(reasons),
        )
