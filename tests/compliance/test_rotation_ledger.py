"""Tests for anti-template visual-grammar rotation ledger."""

from __future__ import annotations

import pytest

from vi_automation.compliance.rotation import (
    TemplateRepetitionError,
    check_visual_grammar_rotation,
)
from vi_automation.schemas.story_spec import VisualGrammar


def test_rejects_exact_repeat_within_window() -> None:
    recent = [
        [VisualGrammar.ARCHIFY_CHOREOGRAPHY, VisualGrammar.PARALLAX_25D],
        [VisualGrammar.ANIMATED_MAP, VisualGrammar.ARCHIVAL_BROLL],
    ]
    with pytest.raises(TemplateRepetitionError):
        check_visual_grammar_rotation(
            [VisualGrammar.ARCHIFY_CHOREOGRAPHY, VisualGrammar.PARALLAX_25D],
            recent,
            window=5,
        )


def test_allows_distinct_or_older_than_window_sequence() -> None:
    seq = [VisualGrammar.ARCHIFY_CHOREOGRAPHY, VisualGrammar.PARALLAX_25D]
    recent = [
        seq,
        [VisualGrammar.ANIMATED_MAP, VisualGrammar.ARCHIVAL_BROLL],
        [VisualGrammar.PROCEDURAL_3D, VisualGrammar.HYPERFRAMES_KINETIC],
        [VisualGrammar.PARALLAX_25D, VisualGrammar.HYPERFRAMES_KINETIC],
        [VisualGrammar.ARCHIVAL_BROLL, VisualGrammar.ARCHIFY_CHOREOGRAPHY],
        [VisualGrammar.ANIMATED_MAP, VisualGrammar.PROCEDURAL_3D],
    ]
    check_visual_grammar_rotation(seq, recent, window=5)
