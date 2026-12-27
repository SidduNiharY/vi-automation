"""Tests for `python -m vi_automation.cli`."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.fakes import FAKE_SHA256, make_sample_story_spec
from vi_automation.cli import main
from vi_automation.schemas.story_spec import AssetProvenance


def test_cli_list_profiles(capsys: pytest.CaptureFixture[str]) -> None:
    rc = main(["list-profiles"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "tech_ai_explainers" in out
    assert "history_psych_stories" in out
    assert "scifi_original_shorts" in out
    assert "autopublish=False" in out


def test_cli_doctor_reports_environment(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("VI_ALLOW_CLOUD_AI", raising=False)
    monkeypatch.setattr("vi_automation.cli.shutil.which", lambda name: f"/usr/bin/{name}")
    rc = main(["doctor"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "node (>=22.19): OK" in out
    assert "ffmpeg: OK" in out
    assert "ffprobe: OK" in out
    assert "VI_ALLOW_CLOUD_AI: False" in out


def test_cli_doctor_fails_when_ffmpeg_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("vi_automation.cli.shutil.which", lambda _name: None)
    assert main(["doctor"]) == 1


def test_cli_validate_spec_and_check_licenses(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clean_spec = make_sample_story_spec()
    clean_path = tmp_path / "clean.json"
    clean_path.write_text(clean_spec.model_dump_json(indent=2), encoding="utf-8")

    assert main(["validate-spec", str(clean_path)]) == 0
    assert main(["check-licenses", str(clean_path)]) == 0
    assert "VSEC-39" in capsys.readouterr().out

    bad_asset = AssetProvenance(
        asset_id="bad-bgm",
        source_name="facebook/musicgen-small",
        model_id="facebook/musicgen-small",
        license_code="CC-BY-NC-4.0",
        sha256=FAKE_SHA256,
        is_audio=True,
    )
    bad_spec = make_sample_story_spec(media_assets=[bad_asset])
    bad_path = tmp_path / "bad.json"
    bad_path.write_text(bad_spec.model_dump_json(indent=2), encoding="utf-8")

    assert main(["check-licenses", str(bad_path)]) == 1
    assert main(["validate-spec", str(bad_path)]) == 1


def test_cli_missing_file_returns_nonzero(tmp_path: Path) -> None:
    missing = tmp_path / "does-not-exist.json"
    assert main(["validate-spec", str(missing)]) == 1
    assert main(["check-licenses", str(missing)]) == 1
