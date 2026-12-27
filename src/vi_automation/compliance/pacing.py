"""U8 pacing/retention linter and G5 anti-plagiarism 8-gram overlap check."""

from __future__ import annotations

import re

from vi_automation.schemas.story_spec import StorySpec, TargetFormat

_TOKEN_RE = re.compile(r"[a-z0-9]+")


class PacingViolationError(ValueError):
    """Raised when a StorySpec violates U8 retention/pacing invariants."""


class PlagiarismOverlapError(ValueError):
    """Raised when script text exceeds the 15% 8-gram overlap threshold (G5)."""


def tokenize_words(text: str) -> list[str]:
    """Normalize text into lowercase alphanumeric word tokens."""
    return _TOKEN_RE.findall(text.lower())


def compute_ngram_set(text: str, n: int = 8) -> set[tuple[str, ...]]:
    """Build the set of contiguous word n-grams from normalized text."""
    tokens = tokenize_words(text)
    if len(tokens) < n:
        return set()
    return {tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)}


def compute_8gram_overlap(script_text: str, reference_texts: list[str], n: int = 8) -> float:
    """Return fraction of script 8-grams appearing in any reference text (0.0 to 1.0)."""
    script_ngrams = compute_ngram_set(script_text, n=n)
    if not script_ngrams:
        return 0.0
    ref_union: set[tuple[str, ...]] = set()
    for ref in reference_texts:
        ref_union.update(compute_ngram_set(ref, n=n))
    if not ref_union:
        return 0.0
    overlap = script_ngrams.intersection(ref_union)
    return len(overlap) / len(script_ngrams)


def check_script_originality(
    script_text: str,
    reference_texts: list[str],
    max_overlap: float = 0.15,
    n: int = 8,
) -> float:
    """Enforce G5 script anti-plagiarism check; raises PlagiarismOverlapError if exceeded."""
    ratio = compute_8gram_overlap(script_text, reference_texts, n=n)
    if ratio > max_overlap:
        raise PlagiarismOverlapError(
            f"Script {n}-gram overlap {ratio:.1%} exceeds maximum allowed {max_overlap:.1%}"
        )
    return ratio


def lint_story_pacing(spec: StorySpec) -> list[str]:
    """Validate U8 3-second hook, pattern-interrupt cadence, and seamless loop structure.

    Returns a list of human-readable warning/info notes; raises PacingViolationError on
    hard failures (filler intro, missing opening motion, excessive gap without interrupt).
    """
    notes: list[str] = []
    if not spec.beats:
        raise PacingViolationError("StorySpec contains no beats")

    beats = sorted(spec.beats, key=lambda b: b.order)
    first_beat = beats[0]

    # (a) 0.0-1.5s hook: reject filler intros and require opening motion.
    if first_beat.is_filler_intro:
        raise PacingViolationError(
            f"U8 violation on beat {first_beat.beat_id!r}: filler intro rejected"
        )
    if not first_beat.has_opening_motion:
        raise PacingViolationError(
            f"U8 violation on beat {first_beat.beat_id!r}: missing opening visual motion (0-1.5s)"
        )

    # (b) Pattern interrupt cadence: 4-7s (Shorts/Reels) vs 15-25s (Long-Form).
    is_long_form = TargetFormat.YOUTUBE_LONG in spec.target_formats
    max_static_gap_s = 25.0 if is_long_form else 7.0
    if first_beat.duration_hint_s > max_static_gap_s:
        raise PacingViolationError(
            f"U8 violation on beat {first_beat.beat_id!r}: duration "
            f"{first_beat.duration_hint_s:.1f}s exceeds max {max_static_gap_s:.1f}s "
            "without pattern interrupt"
        )
    elapsed_since_interrupt = first_beat.duration_hint_s
    prev_grammar = first_beat.visual_grammar

    for beat in beats[1:]:
        if beat.duration_hint_s > max_static_gap_s:
            raise PacingViolationError(
                f"U8 violation on beat {beat.beat_id!r}: duration "
                f"{beat.duration_hint_s:.1f}s exceeds max {max_static_gap_s:.1f}s "
                "without pattern interrupt"
            )
        grammar_changed = beat.visual_grammar != prev_grammar
        if grammar_changed or beat.pattern_interrupt:
            elapsed_since_interrupt = beat.duration_hint_s
        else:
            if elapsed_since_interrupt + beat.duration_hint_s > max_static_gap_s:
                raise PacingViolationError(
                    f"U8 violation on beat {beat.beat_id!r}: "
                    f"{elapsed_since_interrupt + beat.duration_hint_s:.1f}s without "
                    f"visual-grammar change or pattern interrupt (max {max_static_gap_s:.1f}s)"
                )
            elapsed_since_interrupt += beat.duration_hint_s
        prev_grammar = beat.visual_grammar

    # (c) Seamless loop guidance for Shorts/Reels.
    if spec.seamless_loop:
        last_beat = beats[-1]
        if last_beat.narration_text.strip().endswith((".", "!", "?")):
            notes.append(
                f"seamless_loop=True: verify beat {last_beat.beat_id!r} grammatically bridges "
                f"into beat {first_beat.beat_id!r} word 1"
            )
        else:
            notes.append("seamless_loop=True: open-ended final beat verified")

    return notes
