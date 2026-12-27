"""Tests for U8 pacing linter and G5 8-gram anti-plagiarism overlap check."""

from __future__ import annotations

import pytest

from tests.fakes import make_sample_story_spec
from vi_automation.compliance.pacing import (
    PacingViolationError,
    PlagiarismOverlapError,
    check_script_originality,
    compute_8gram_overlap,
    lint_story_pacing,
)
from vi_automation.schemas.story_spec import TargetFormat, VisualGrammar


def test_pacing_linter_passes_valid_short() -> None:
    spec = make_sample_story_spec(seamless_loop=True)
    notes = lint_story_pacing(spec)
    assert any("seamless_loop=True" in note for note in notes)


def test_pacing_linter_rejects_filler_intro_and_missing_motion() -> None:
    with pytest.raises(PacingViolationError, match="filler intro"):
        lint_story_pacing(make_sample_story_spec(is_filler_intro=True))

    with pytest.raises(PacingViolationError, match="missing opening visual motion"):
        lint_story_pacing(make_sample_story_spec(has_opening_motion=False))


def test_pacing_linter_rejects_long_static_gap_in_short() -> None:
    spec = make_sample_story_spec(
        target_formats=[TargetFormat.YOUTUBE_SHORT],
        grammars=[
            VisualGrammar.ARCHIFY_CHOREOGRAPHY,
            VisualGrammar.ARCHIFY_CHOREOGRAPHY,
            VisualGrammar.PARALLAX_25D,
        ],
        duration_per_beat_s=5.0,
    )
    # Turn off pattern interrupt on beat 1 so 10s passes without interrupt.
    spec.beats[1].pattern_interrupt = False
    with pytest.raises(PacingViolationError, match="without visual-grammar change"):
        lint_story_pacing(spec)


def test_pacing_linter_rejects_oversized_single_beat_in_short() -> None:
    spec = make_sample_story_spec(
        target_formats=[TargetFormat.YOUTUBE_SHORT],
        duration_per_beat_s=15.0,
    )
    with pytest.raises(PacingViolationError, match=r"exceeds max 7\.0s"):
        lint_story_pacing(spec)

    spec_mid = make_sample_story_spec(
        target_formats=[TargetFormat.YOUTUBE_SHORT],
        duration_per_beat_s=5.0,
    )
    spec_mid.beats[1].duration_hint_s = 7.5
    with pytest.raises(PacingViolationError, match=r"exceeds max 7\.0s"):
        lint_story_pacing(spec_mid)


def test_anti_plagiarism_8gram_overlap_check() -> None:
    source = (
        "Zero trust architecture eliminates implicit trust across every container "
        "boundary and requires cryptographic verification before opening sockets."
    )
    copied = (
        "Zero trust architecture eliminates implicit trust across every container "
        "boundary and requires cryptographic verification before opening sockets today."
    )
    original = (
        "Imagine locking every program inside a silent room with no phone line "
        "so even a clever prompt trick cannot reach your private secrets."
    )
    assert compute_8gram_overlap(copied, [source]) > 0.80
    with pytest.raises(PlagiarismOverlapError):
        check_script_originality(copied, [source], max_overlap=0.15)

    overlap = check_script_originality(original, [source], max_overlap=0.15)
    assert overlap == 0.0
