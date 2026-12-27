"""Tests for compliance CLI validator (`python -m vi_automation.compliance.validate`)."""

from __future__ import annotations

from pathlib import Path

from tests.fakes import make_sample_story_spec
from vi_automation.compliance.validate import main


def test_validate_cli_accepts_clean_story_spec(tmp_path: Path) -> None:
    spec_path = tmp_path / "story_spec.json"
    spec_path.write_text(make_sample_story_spec().model_dump_json(indent=2), encoding="utf-8")
    assert main([str(spec_path)]) == 0


def test_validate_cli_rejects_plagiarized_story_spec(tmp_path: Path) -> None:
    spec = make_sample_story_spec(
        source_excerpts=[
            "Beat 0 explores why isolated sandboxes stop prompt injection cascades. "
            "Beat 1 explores why isolated sandboxes stop prompt injection cascades."
        ]
    )
    spec_path = tmp_path / "bad_spec.json"
    spec_path.write_text(spec.model_dump_json(indent=2), encoding="utf-8")
    assert main([str(spec_path)]) == 1
