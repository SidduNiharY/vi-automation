"""U8 pacing/retention linter and G5 anti-plagiarism 8-gram overlap check."""

from __future__ import annotations

import math
import re
from collections.abc import Sequence

from vi_automation.schemas.story_spec import StoryBeat, StorySpec, TargetFormat

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_SENTENCE_SPLIT_RE = re.compile(r"[.!?]+")

BANNED_AI_SLOP_PHRASES: tuple[str, ...] = (
    "in today's fast-paced world",
    "in todays fast paced world",
    "in today's fast paced world",
    "game-changer",
    "game changer",
    "delve",
    "revolutionize",
    "unlock the power",
    "tapestry",
    "let's dive in",
    "lets dive in",
    "ever-evolving landscape",
    "in this video we will",
    "without further ado",
    "at the end of the day",
)

_LOOP_DISALLOWED_OUTROS: tuple[str, ...] = (
    "thanks for watching",
    "thank you for watching",
    "in conclusion",
    "don't forget to subscribe",
    "dont forget to subscribe",
    "hit that subscribe",
    "like and subscribe",
)

_OPEN_CONNECTIVE_ENDINGS: frozenset[str] = frozenset(
    {
        "and",
        "but",
        "because",
        "so",
        "which",
        "that",
        "while",
        "when",
        "if",
        "before",
        "until",
        "where",
        "unless",
        "though",
        "since",
        "as",
        "for",
        "to",
        "of",
        "into",
    }
)


class PacingViolationError(ValueError):
    """Raised when a StorySpec violates U8 retention/pacing invariants."""


class PlagiarismOverlapError(ValueError):
    """Raised when script text exceeds the 15% 8-gram overlap threshold (G5)."""


class AntiSlopViolationError(ValueError):
    """Raised when script copy fails U11 anti-slop cliché, variance, or WPM cadence checks."""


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


def _norm_phrase_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().replace("\u2019", "'")).strip()


def _sentence_word_counts(text: str) -> list[int]:
    counts: list[int] = []
    for chunk in _SENTENCE_SPLIT_RE.split(text):
        words = tokenize_words(chunk)
        if words:
            counts.append(len(words))
    return counts


def _phrase_matches(norm_text: str, phrase: str) -> bool:
    escaped = re.escape(phrase)
    return bool(re.search(rf"(?<![a-z0-9]){escaped}(?![a-z0-9])", norm_text))


def check_anti_slop_and_cadence(
    beats: Sequence[StoryBeat],
    *,
    target_wpm_range: tuple[float, float] = (130.0, 175.0),
) -> list[str]:
    """Enforce U11 anti-slop clichés, sentence-length variance, and spoken WPM cadence.

    Returns diagnostic note strings when passing; raises AntiSlopViolationError on failure.
    """
    if not beats:
        raise AntiSlopViolationError("U11 violation: cannot evaluate empty beat sequence")

    min_wpm, max_wpm = target_wpm_range
    if min_wpm <= 0 or min_wpm > max_wpm:
        raise ValueError(f"Invalid target_wpm_range: {target_wpm_range!r}")

    ordered = sorted(beats, key=lambda b: b.order)
    full_text = " ".join(b.narration_text.strip() for b in ordered)
    norm_text = _norm_phrase_text(full_text)

    # 1. Banned AI-slop cliché check
    cliche_hits: list[str] = []
    for phrase in BANNED_AI_SLOP_PHRASES:
        if _phrase_matches(norm_text, phrase):
            cliche_hits.append(phrase)
    if cliche_hits:
        raise AntiSlopViolationError(
            "U11 anti-slop violation: banned cliché phrase(s) detected: " + ", ".join(cliche_hits)
        )

    # 2. Spoken-word WPM cadence envelope
    total_words = len(tokenize_words(full_text))
    total_duration_s = sum(b.duration_hint_s for b in ordered)
    if total_duration_s <= 0:
        raise AntiSlopViolationError("U11 violation: total beat duration must be > 0s")
    wpm = (total_words / total_duration_s) * 60.0
    if wpm < min_wpm or wpm > max_wpm:
        raise AntiSlopViolationError(
            f"U11 cadence violation: script pace {wpm:.1f} WPM outside target range "
            f"[{min_wpm:.1f}, {max_wpm:.1f}] WPM ({total_words} words / {total_duration_s:.1f}s)"
        )

    # 3. Sentence-length variance check (flags monotone robotic rhythm on 4+ sentences)
    sent_lengths = _sentence_word_counts(full_text)
    notes: list[str] = [f"wpm={wpm:.1f}", f"sentences={len(sent_lengths)}"]
    if len(sent_lengths) >= 4:
        mean = sum(sent_lengths) / len(sent_lengths)
        variance = sum((length - mean) ** 2 for length in sent_lengths) / len(sent_lengths)
        stdev = math.sqrt(variance)
        notes.append(f"sentence_len_stdev={stdev:.2f}")
        if stdev < 1.5:
            raise AntiSlopViolationError(
                f"U11 cadence violation: monotone sentence lengths {sent_lengths} "
                f"(stdev={stdev:.2f} < 1.50); alternate short punches with tension builders"
            )
    elif len(sent_lengths) >= 2:
        mean = sum(sent_lengths) / len(sent_lengths)
        variance = sum((length - mean) ** 2 for length in sent_lengths) / len(sent_lengths)
        notes.append(f"sentence_len_stdev={math.sqrt(variance):.2f}")

    return notes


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

    # (c) Seamless loop verification & guidance for Shorts/Reels (U8 + U12).
    if spec.seamless_loop:
        last_beat = beats[-1]
        last_raw = last_beat.narration_text.strip()
        last_norm = _norm_phrase_text(last_raw)
        for outro in _LOOP_DISALLOWED_OUTROS:
            if _phrase_matches(last_norm, outro):
                raise PacingViolationError(
                    f"U12 seamless_loop violation on beat {last_beat.beat_id!r}: "
                    f"closed outro phrase {outro!r} breaks loop back into beat "
                    f"{first_beat.beat_id!r}"
                )

        last_tokens = tokenize_words(last_raw)
        last_word = last_tokens[-1] if last_tokens else ""
        if last_raw.endswith((".", "!", "?")):
            notes.append(
                f"seamless_loop=True: verify beat {last_beat.beat_id!r} grammatically bridges "
                f"into beat {first_beat.beat_id!r} word 1 (terminal punctuation detected)"
            )
        elif (
            last_raw.endswith((",", "\u2014", "...", "\u2013"))
            or last_word in _OPEN_CONNECTIVE_ENDINGS
        ):
            notes.append(
                f"seamless_loop=True: open connective ending verified on beat "
                f"{last_beat.beat_id!r} -> {first_beat.beat_id!r}"
            )
        else:
            notes.append("seamless_loop=True: open-ended final beat verified")

    return notes
