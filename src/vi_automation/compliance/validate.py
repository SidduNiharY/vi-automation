"""CLI validator: `python -m vi_automation.compliance.validate <story_spec.json>`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from vi_automation.compliance.disclosure import evaluate_synthetic_disclosure
from vi_automation.compliance.licenses import BannedLicenseError, validate_story_spec_compliance
from vi_automation.compliance.pacing import (
    PacingViolationError,
    PlagiarismOverlapError,
    check_script_originality,
    lint_story_pacing,
)
from vi_automation.schemas.story_spec import StorySpec


def validate_story_spec_file(spec_path: Path, max_8gram_overlap: float = 0.15) -> list[str]:
    """Run schema, VSEC-39 license, U8 pacing, G5 plagiarism, and disclosure checks."""
    spec = StorySpec.model_validate_json(spec_path.read_text(encoding="utf-8"))
    attributions = validate_story_spec_compliance(spec)
    pacing_notes = lint_story_pacing(spec)

    if spec.provenance.source_excerpts:
        full_script = " ".join(beat.narration_text for beat in spec.beats)
        check_script_originality(
            full_script,
            spec.provenance.source_excerpts,
            max_overlap=max_8gram_overlap,
        )

    decision = evaluate_synthetic_disclosure(spec)
    summary = [
        f"OK: {spec.episode_id} ({len(spec.beats)} beats, {spec.total_duration_s:.1f}s)",
        f"Grammars: {sorted(g.value for g in spec.distinct_visual_grammars)}",
        f"Disclosure required: {decision.youtube_contains_synthetic_media}",
    ]
    if attributions:
        summary.append(f"Attributions ({len(attributions)}): " + " | ".join(attributions))
    summary.extend(f"Note: {note}" for note in pacing_notes)
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate a StorySpec JSON against VSEC-39 & U8")
    parser.add_argument("spec_path", type=Path, help="Path to story_spec.json")
    parser.add_argument("--max-overlap", type=float, default=0.15)
    args = parser.parse_args(argv)

    if not args.spec_path.exists():
        print(f"ERROR: StorySpec file not found: {args.spec_path}", file=sys.stderr)
        return 1

    try:
        lines = validate_story_spec_file(args.spec_path, max_8gram_overlap=args.max_overlap)
    except (BannedLicenseError, PacingViolationError, PlagiarismOverlapError, ValueError) as exc:
        print(f"ERROR [COMPLIANCE]: {exc}", file=sys.stderr)
        return 1

    for line in lines:
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
