"""Anti-template visual-grammar rotation ledger protecting YPP originality."""

from __future__ import annotations

from collections.abc import Sequence

from vi_automation.schemas.story_spec import VisualGrammar


class TemplateRepetitionError(ValueError):
    """Raised when an episode repeats a recent visual-grammar sequence."""


def check_visual_grammar_rotation(
    candidate_seq: Sequence[VisualGrammar],
    recent_sequences: Sequence[Sequence[VisualGrammar]],
    window: int = 5,
) -> None:
    """Reject candidate visual-grammar sequence if it exactly matches any of the last `window`."""
    candidate = tuple(candidate_seq)
    if not candidate:
        raise TemplateRepetitionError("Visual-grammar sequence cannot be empty")
    recent_window = list(recent_sequences)[-window:] if window > 0 else []
    for idx, previous in enumerate(recent_window):
        if tuple(previous) == candidate:
            raise TemplateRepetitionError(
                f"Visual-grammar sequence {[g.value for g in candidate]} repeats recent "
                f"episode at window index {idx}"
            )
