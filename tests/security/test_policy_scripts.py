"""Tests for VSEC-30 / VSEC-19 / VSEC-39 policy scripts."""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
_SHA_PIN_RE = re.compile(r"^[^@\s]+@[0-9a-f]{40}$")


def _load_script(name: str):
    path = SCRIPTS_DIR / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"vi_script_{name}", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_check_deps_passes_repo_and_flags_unapproved(tmp_path: Path) -> None:
    check_deps = _load_script("check_deps")
    approved = REPO_ROOT / "infra" / "policy" / "approved_deps.yaml"
    assert check_deps.check_approved_deps(REPO_ROOT / "pyproject.toml", approved) == []

    synthetic = tmp_path / "pyproject.toml"
    synthetic.write_text(
        '[project]\nname = "demo"\nversion = "0.1.0"\ndependencies = ["evil-unapproved>=1.0"]\n',
        encoding="utf-8",
    )
    assert check_deps.check_approved_deps(synthetic, approved) == ["evil-unapproved"]


def test_check_skills_validates_agents_md_and_flags_unknown_skill(tmp_path: Path) -> None:
    check_skills = _load_script("check_skills")
    assert check_skills.check_agents_allowlist(REPO_ROOT / "AGENTS.md") == []

    skills_dir = tmp_path / "skills"
    unknown = skills_dir / "rogue-skill"
    unknown.mkdir(parents=True)
    (unknown / "SKILL.md").write_text("# rogue", encoding="utf-8")
    errors = check_skills.check_agents_allowlist(REPO_ROOT / "AGENTS.md", skills_dir)
    assert any("rogue-skill" in err for err in errors)


def test_check_licenses_and_model_files(tmp_path: Path) -> None:
    check_licenses = _load_script("check_licenses")
    assert check_licenses.check_profiles(REPO_ROOT / "config" / "profiles") == []
    assert check_licenses.scan_banned_terms_in_configs([REPO_ROOT / "config" / "profiles"]) == []

    bad_profiles = tmp_path / "profiles"
    bad_profiles.mkdir()
    (bad_profiles / "bad.yaml").write_text(
        (
            "profile_id: bad\n"
            "display_name: Bad\n"
            "language_code: en-US\n"
            "niche: test\n"
            "default_formats: [youtube_short]\n"
            "allowed_visual_grammars: [archify_choreography, parallax_25d]\n"
            "sourcing_mode: local_lore_airgapped\n"
            "voice_preset: Kokoro-82M-ONNX\n"
            "voice_blend:\n"
            "  engine: edge_tts\n"
            "  license_code: Apache-2.0\n"
            "  models: [Kokoro-82M-ONNX]\n"
            "  components:\n"
            "    - voice_id: af_heart\n"
            "      weight: 1.0\n"
            "warmup_cadence:\n"
            "  max_longform_per_week: 0\n"
            "  max_shorts_per_week: 2\n"
            "  max_daily_uploads: 1\n"
        ),
        encoding="utf-8",
    )
    engine_errors = check_licenses.check_profiles(bad_profiles)
    assert any("edge_tts" in err for err in engine_errors)

    bad_cfg = tmp_path / "configs"
    bad_cfg.mkdir()
    (bad_cfg / "trap.yaml").write_text(
        "image: FLUX.1-dev\nmusic: pixabay_audio\nlicense: CC BY-SA 4.0\n",
        encoding="utf-8",
    )
    term_errors = check_licenses.scan_banned_terms_in_configs([bad_cfg])
    assert any("flux-1-dev" in err for err in term_errors)
    assert any("pixabay-audio" in err for err in term_errors)
    assert any("cc-by-sa" in err for err in term_errors)

    bad_phase14_dir = tmp_path / "p14_src"
    bad_phase14_dir.mkdir()
    (bad_phase14_dir / "rig.py").write_text(
        "BACKEND = 'nvdiffrast'\nMOTION = 'amass'\nLIP = 'latentsync'\nMODEL = 'hy-motion'\n",
        encoding="utf-8",
    )
    p14_errors = check_licenses.scan_phase14_banned_in_paths([bad_phase14_dir])
    assert len(p14_errors) == 1
    assert "nvdiffrast" in p14_errors[0]
    (bad_phase14_dir / "other.py").write_text(
        "USE_SONIC = True\nAVATAR = 'readyplayerme'\n", encoding="utf-8"
    )
    p14_errors_multi = check_licenses.scan_phase14_banned_in_paths([bad_phase14_dir])
    assert len(p14_errors_multi) == 2

    # Ensure harmless substrings like "supersonic" / "sample" do NOT false-positive
    clean_p14_dir = tmp_path / "p14_clean"
    clean_p14_dir.mkdir()
    (clean_p14_dir / "ok.py").write_text(
        "MODE = 'supersonic_boom'\nCOUNT = 'examples'\n", encoding="utf-8"
    )
    assert check_licenses.scan_phase14_banned_in_paths([clean_p14_dir]) == []

    check_models = _load_script("check_model_files")
    safe_dir = tmp_path / "safe"
    safe_dir.mkdir()
    (safe_dir / "kokoro.onnx").write_bytes(b"ok")
    (safe_dir / "manifest.json").write_text("{}", encoding="utf-8")
    assert check_models.check_model_directory(safe_dir) == []

    bad_dir = tmp_path / "bad"
    bad_dir.mkdir()
    (bad_dir / "model.ckpt").write_bytes(b"unsafe")
    (bad_dir / "weights.pkl").write_bytes(b"unsafe")
    (bad_dir / "legacy.pt.gz").write_bytes(b"unsafe")
    (bad_dir / "backup.ckpt.bak").write_bytes(b"unsafe")
    (bad_dir / "mystery.weights").write_bytes(b"unapproved")
    violations = check_models.check_model_directory(bad_dir)
    assert len(violations) == 5


def test_ci_workflow_pins_all_actions_to_40_char_sha() -> None:
    ci_path = REPO_ROOT / ".github" / "workflows" / "ci.yml"
    assert ci_path.exists(), "Missing .github/workflows/ci.yml"
    workflow = yaml.safe_load(ci_path.read_text(encoding="utf-8"))
    jobs = workflow.get("jobs", {})
    assert jobs, "CI workflow must define at least one job"

    uses_refs: list[str] = []
    for job in jobs.values():
        if isinstance(job.get("uses"), str):
            uses_refs.append(job["uses"])
        for step in job.get("steps", []) or []:
            if isinstance(step, dict) and isinstance(step.get("uses"), str):
                uses_refs.append(step["uses"])

    assert uses_refs, "CI workflow must reference GitHub Actions"
    unpinned = [ref for ref in uses_refs if not _SHA_PIN_RE.match(ref)]
    assert unpinned == [], f"Unpinned GitHub Actions (VSEC-08): {unpinned}"
