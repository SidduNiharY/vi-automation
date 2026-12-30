"""Tests for U8 pacing linter and G5 8-gram anti-plagiarism overlap check."""

from __future__ import annotations

import pytest

from tests.fakes import make_sample_story_spec
from vi_automation.compliance.pacing import (
    AntiSlopViolationError,
    PacingViolationError,
    PlagiarismOverlapError,
    check_anti_slop_and_cadence,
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


@pytest.mark.parametrize(
    "cliche_line",
    [
        "In today's fast-paced world, AI agents need sandboxes.",
        "This architecture is a true game-changer for security.",
        "Let us delve deeper into container isolation.",
        "It will revolutionize how teams ship video code.",
        "Unlock the power of local models right now.",
        "Security is a rich tapestry of strict layers.",
    ],
)
def test_anti_slop_rejects_banned_cliches(cliche_line: str) -> None:
    spec = make_sample_story_spec(duration_per_beat_s=3.5)
    spec.beats[0].narration_text = cliche_line
    with pytest.raises(AntiSlopViolationError, match="cliché"):
        check_anti_slop_and_cadence(spec.beats)


def test_anti_slop_passes_varied_spoken_cadence_and_flags_wpm_or_monotone() -> None:
    spec = make_sample_story_spec(duration_per_beat_s=5.0)
    # 3 beats, 15s total -> target ~36-40 words (~144-160 WPM) with varied sentence lengths
    spec.beats[0].narration_text = "Stop. Your agent just leaked a token in two seconds."
    spec.beats[
        1
    ].narration_text = (
        "Most builders trust a single prompt filter and pray nobody sneaks a bad link."
    )
    spec.beats[
        2
    ].narration_text = "Zero-network sandboxes kill the socket before data moves. Clean and final."
    notes = check_anti_slop_and_cadence(spec.beats)
    assert any(n.startswith("wpm=") for n in notes)

    # Too slow WPM
    slow_spec = make_sample_story_spec(duration_per_beat_s=10.0)
    slow_spec.beats[0].narration_text = "Stop now."
    slow_spec.beats[1].narration_text = "Wait here."
    slow_spec.beats[2].narration_text = "Done."
    with pytest.raises(AntiSlopViolationError, match="WPM"):
        check_anti_slop_and_cadence(slow_spec.beats)

    # Monotone identical sentence lengths across 4 sentences (40 words / 15s = 160 WPM)
    mono = make_sample_story_spec(duration_per_beat_s=5.0)
    mono.beats[0].narration_text = (
        "One two three four five six seven eight nine ten. "
        "One two three four five six seven eight nine ten."
    )
    mono.beats[1].narration_text = "One two three four five six seven eight nine ten."
    mono.beats[2].narration_text = "One two three four five six seven eight nine ten."
    with pytest.raises(AntiSlopViolationError, match="monotone"):
        check_anti_slop_and_cadence(mono.beats)


def test_seamless_loop_rejects_closed_outro_and_verifies_connective() -> None:
    closed = make_sample_story_spec(seamless_loop=True)
    closed.beats[-1].narration_text = "And that is everything. Thanks for watching."
    with pytest.raises(PacingViolationError, match="closed outro"):
        lint_story_pacing(closed)

    connective = make_sample_story_spec(seamless_loop=True)
    connective.beats[-1].narration_text = "Which means the only way to survive is because"
    notes = lint_story_pacing(connective)
    assert any("open connective ending verified" in n for n in notes)
