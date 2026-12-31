#!/usr/bin/env python3
"""Frozen holdout evaluation harness for autoresearch / DSPy GEPA prompt evolution (U23).

Usage:
    uv run --no-sync python scripts/eval_director.py \
        --prompts config/director_prompts.yaml \
        --results-tsv data/rl/results.tsv
"""

from __future__ import annotations

import argparse
import csv
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from vi_automation.compliance.pacing import (
    AntiSlopViolationError,
    check_anti_slop_and_cadence,
)
from vi_automation.rl.gepa_runner import (
    DirectorPromptPolicy,
    PromptCandidateScore,
    load_director_prompts,
)
from vi_automation.schemas.story_spec import StoryBeat, VisualGrammar

DEFAULT_HOLDOUT_CASES: tuple[dict[str, Any], ...] = (
    {
        "case_id": "holdout-tech-01",
        "topic": "Docker network_mode none isolation",
        "preferred_hook_keywords": ["zero", "kernel", "socket", "flag"],
        "beats": [
            {
                "beat_id": "b0",
                "order": 0,
                "narration_text": (
                    "Zero sockets. One Linux kernel flag cuts off every rogue AI "
                    "exfiltration route."
                ),
                "duration_hint_s": 5.0,
                "visual_grammar": "parallax_25d",
            },
            {
                "beat_id": "b1",
                "order": 1,
                "narration_text": (
                    "When Docker detaches eth0, even a compromised parser cannot phone home."
                ),
                "duration_hint_s": 4.8,
                "visual_grammar": "archify_choreography",
            },
            {
                "beat_id": "b2",
                "order": 2,
                "narration_text": (
                    "No route out. Kernel isolation beats prompt luck every single time."
                ),
                "duration_hint_s": 4.2,
                "visual_grammar": "hyperframes_kinetic",
            },
        ],
    },
    {
        "case_id": "holdout-hist-01",
        "topic": "Antikythera bronze gear accuracy",
        "preferred_hook_keywords": ["bronze", "eclipse", "2000", "gears"],
        "beats": [
            {
                "beat_id": "b0",
                "order": 0,
                "narration_text": (
                    "Thirty bronze gears predicted eclipses 2000 years before modern computers."
                ),
                "duration_hint_s": 4.5,
                "visual_grammar": "archival_broll",
            },
            {
                "beat_id": "b1",
                "order": 1,
                "narration_text": (
                    "Divers pulled the corroded lump from a Greek shipwreck in 1901."
                ),
                "duration_hint_s": 4.5,
                "visual_grammar": "animated_map",
            },
            {
                "beat_id": "b2",
                "order": 2,
                "narration_text": (
                    "X-ray tomography revealed pin-and-slot epicyclic motion tracking the Moon."
                ),
                "duration_hint_s": 4.5,
                "visual_grammar": "procedural_3d",
            },
        ],
    },
)


def evaluate_policy_on_holdout(
    policy: DirectorPromptPolicy,
    holdout_cases: list[dict[str, Any]] | None = None,
) -> PromptCandidateScore:
    """Deterministically score a DirectorPromptPolicy against frozen holdout episodes."""
    cases = holdout_cases if holdout_cases is not None else list(DEFAULT_HOLDOUT_CASES)
    if not cases:
        raise ValueError("Holdout evaluation requires at least 1 frozen case.")

    policy_blob = " ".join(
        [
            *policy.pass1_outline_rules,
            *policy.pass2_hook_rules,
            *policy.pass3_copywriter_rules,
            *policy.pass4_critic_rules,
            *policy.pass5_visual_rules,
        ]
    ).lower()

    # Check policy rule coverage (fact binding, hook specificity, cadence, 3-layer UI).
    required_signals = (
        "factclaim",
        "wpm",
        "curated_registry_block_ids",
        "style bible",
        "cliché",
    )
    rule_coverage = sum(1 for sig in required_signals if sig in policy_blob) / len(required_signals)

    anti_slop_violations = 0
    schema_regressions = 0
    hook_hits = 0

    for case in cases:
        try:
            beats = [
                StoryBeat(
                    beat_id=str(b["beat_id"]),
                    order=int(b["order"]),
                    narration_text=str(b["narration_text"]),
                    duration_hint_s=float(b["duration_hint_s"]),
                    visual_grammar=VisualGrammar(str(b["visual_grammar"])),
                )
                for b in case["beats"]
            ]
        except Exception:
            schema_regressions += 1
            continue

        try:
            check_anti_slop_and_cadence(beats)
        except AntiSlopViolationError:
            anti_slop_violations += 1

        hook_text = beats[0].narration_text.lower()
        keywords = [str(k).lower() for k in case.get("preferred_hook_keywords", [])]
        if not keywords or any(k in hook_text for k in keywords):
            hook_hits += 1

    hook_ratio = hook_hits / len(cases)
    pref_accuracy = round(min(1.0, 0.55 * hook_ratio + 0.45 * rule_coverage), 6)
    hook_quality = round(min(1.0, 0.65 * hook_ratio + 0.35 * rule_coverage), 6)

    return PromptCandidateScore(
        policy_version=policy.policy_version,
        preference_accuracy=pref_accuracy,
        hook_quality_score=hook_quality,
        anti_slop_violations=anti_slop_violations,
        schema_regressions=schema_regressions,
    )


def append_results_tsv(
    tsv_path: Path,
    score: PromptCandidateScore,
    *,
    decision: str = "eval",
) -> Path:
    """Append one autoresearch evaluation row to `results.tsv`."""
    tsv_path.parent.mkdir(parents=True, exist_ok=True)
    write_header = not tsv_path.exists()
    with tsv_path.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t")
        if write_header:
            writer.writerow(
                [
                    "timestamp_utc",
                    "policy_version",
                    "preference_accuracy",
                    "hook_quality_score",
                    "anti_slop_violations",
                    "schema_regressions",
                    "decision",
                ]
            )
        writer.writerow(
            [
                datetime.now(UTC).isoformat(),
                score.policy_version,
                f"{score.preference_accuracy:.6f}",
                f"{score.hook_quality_score:.6f}",
                score.anti_slop_violations,
                score.schema_regressions,
                decision,
            ]
        )
    return tsv_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Evaluate director_prompts.yaml against frozen holdout episodes (U23)."
    )
    parser.add_argument(
        "--prompts",
        type=Path,
        default=Path("config/director_prompts.yaml"),
        help="Path to versioned director_prompts.yaml policy file.",
    )
    parser.add_argument(
        "--holdout",
        type=Path,
        default=None,
        help="Optional JSON file containing frozen holdout evaluation cases.",
    )
    parser.add_argument(
        "--results-tsv",
        type=Path,
        default=None,
        help="Optional TSV file path to append the evaluation row.",
    )
    args = parser.parse_args(argv)

    policy = load_director_prompts(args.prompts)
    holdout_cases = (
        json.loads(args.holdout.read_text(encoding="utf-8")) if args.holdout is not None else None
    )
    score = evaluate_policy_on_holdout(policy, holdout_cases)

    if args.results_tsv is not None:
        append_results_tsv(args.results_tsv, score)

    print(json.dumps(score.model_dump(mode="json"), indent=2))
    return 0 if score.is_compliant else 1


if __name__ == "__main__":
    raise SystemExit(main())
