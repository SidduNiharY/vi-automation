"""Tests for U25 model catalog compliance and resumable pull_models.py."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from collections import namedtuple
from pathlib import Path

import httpx
import pytest

from vi_automation.compliance.licenses import BannedLicenseError

REPO_ROOT = Path(__file__).resolve().parents[2]
CATALOG_PATH = REPO_ROOT / "config" / "model_catalog.yaml"
PULL_SCRIPT = REPO_ROOT / "scripts" / "pull_models.py"

_DiskUsage = namedtuple("_DiskUsage", ["total", "used", "free"])


def _load_pull_module():
    spec = importlib.util.spec_from_file_location("vi_pull_models", PULL_SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_model_catalog_passes_vsec39_and_vsec19() -> None:
    mod = _load_pull_module()
    catalog = mod.load_model_catalog(CATALOG_PATH)
    ids = {e.model_id for e in catalog}
    assert {
        "qwen3.5:9b",
        "gemma4:e4b",
        "qwen3.5:4b",
        "gemma4:e2b-it-qat",
        "bge-m3:latest",
        "kokoro-82m-v1.0-onnx",
        "faster-whisper-small-en",
        "depth-anything-v2-small-onnx",
        "z-image-turbo-q4-k-m",
        "chatterbox-turbo",
        "ace-step-1.5-turbo",
        "wan2.2-ti2v-5b-q4",
    }.issubset(ids)

    for entry in catalog:
        mod.validate_catalog_entry(entry)


def test_generate_cc0_sfx_pack_creates_16_valid_wavs(tmp_path: Path) -> None:
    import wave

    sfx_script = REPO_ROOT / "scripts" / "generate_cc0_sfx_pack.py"
    spec = importlib.util.spec_from_file_location("vi_gen_sfx", sfx_script)
    assert spec and spec.loader
    sfx_mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = sfx_mod
    spec.loader.exec_module(sfx_mod)

    out_dir = tmp_path / "sfx-pack"
    manifest = sfx_mod.generate_pack(out_dir)
    assert manifest["license"] == "CC0-1.0"
    assert manifest["count"] == 16
    assert (out_dir / "manifest.json").is_file()

    saved = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
    for key, info in saved["assets"].items():
        wav_path = out_dir / info["filename"]
        assert wav_path.is_file(), f"Missing {key}"
        assert hashlib.sha256(wav_path.read_bytes()).hexdigest() == info["sha256"]
        with wave.open(str(wav_path), "rb") as wf:
            assert wf.getframerate() == 48_000
            assert wf.getnchannels() == 2
            assert wf.getnframes() > 0


def test_pull_models_rejects_banned_licenses_and_pickle_formats(tmp_path: Path) -> None:
    mod = _load_pull_module()

    bad_license = mod.ModelCatalogEntry(
        model_id="k2-fsa/OmniVoice",
        display_name="Bad",
        role="TTS",
        backend="onnx",
        license_code="Apache-2.0",
        size_gb=1.0,
        vram_fit="no",
        required=False,
        files=(),
    )
    with pytest.raises(BannedLicenseError):
        mod.validate_catalog_entry(bad_license)

    bad_ext = mod.ModelCatalogEntry(
        model_id="safe-model",
        display_name="Pickle",
        role="Test",
        backend="onnx",
        license_code="Apache-2.0",
        size_gb=0.1,
        vram_fit="yes",
        required=False,
        files=(
            mod.ModelFileSpec(
                url="https://huggingface.co/org/repo/resolve/main/weights.pt",
                rel_path="safe-model/weights.pt",
                sha256=None,
                file_format="pt",
            ),
        ),
    )
    with pytest.raises(mod.ModelProvisioningError, match="forbidden weight extension"):
        mod.validate_catalog_entry(bad_ext)

    bad_bin = mod.ModelCatalogEntry(
        model_id="safe-model",
        display_name="Random Bin",
        role="Test",
        backend="onnx",
        license_code="Apache-2.0",
        size_gb=0.1,
        vram_fit="yes",
        required=False,
        files=(
            mod.ModelFileSpec(
                url="https://huggingface.co/org/repo/resolve/main/arbitrary.bin",
                rel_path="safe-model/arbitrary.bin",
                sha256=None,
                file_format="bin",
            ),
        ),
    )
    with pytest.raises(mod.ModelProvisioningError, match=r"non-allowlisted \.bin"):
        mod.validate_catalog_entry(bad_bin)

    # Reject non-NPZ magic header for voices-v1.0.bin
    fake_voices = tmp_path / "voices-v1.0.bin"
    fake_voices.write_bytes(b"\x80\x04not-an-npz-file")
    with pytest.raises(mod.ModelProvisioningError, match="NPZ magic check failed"):
        mod.verify_binary_magic("kokoro-82m-v1.0-onnx/voices-v1.0.bin", fake_voices)


def test_pull_models_range_resume_sha256_and_inventory(tmp_path: Path) -> None:
    mod = _load_pull_module()
    models_dir = tmp_path / "models"
    status_dir = tmp_path / "status"
    models_dir.mkdir()

    onnx_payload = b"ONNX_FAKE_HEADER_" + b"A" * 64
    onnx_sha = hashlib.sha256(onnx_payload).hexdigest()
    voices_payload = b"PK\x03\x04_FAKE_NPZ_VOICES_" + b"B" * 64
    voices_sha = hashlib.sha256(voices_payload).hexdigest()

    # Seed partial .part file to exercise HTTP Range resume.
    partial_dir = models_dir / "kokoro-82m-v1.0-onnx"
    partial_dir.mkdir(parents=True)
    (partial_dir / "kokoro-v1.0.onnx.part").write_bytes(onnx_payload[:20])

    seen_ranges: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        rng = request.headers.get("range")
        seen_ranges.append(rng)
        if str(request.url).endswith("kokoro-v1.0.onnx"):
            assert rng == "bytes=20-"
            return httpx.Response(206, content=onnx_payload[20:])
        return httpx.Response(200, content=voices_payload)

    entry = mod.ModelCatalogEntry(
        model_id="kokoro-82m-v1.0-onnx",
        display_name="Kokoro-82M v1.0",
        role="TTS",
        backend="onnx",
        license_code="Apache-2.0",
        size_gb=0.35,
        vram_fit="CPU",
        required=True,
        files=(
            mod.ModelFileSpec(
                url="https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/kokoro-v1.0.onnx",
                rel_path="kokoro-82m-v1.0-onnx/kokoro-v1.0.onnx",
                sha256=onnx_sha,
                file_format="onnx",
            ),
            mod.ModelFileSpec(
                url="https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/voices-v1.0.bin",
                rel_path="kokoro-82m-v1.0-onnx/voices-v1.0.bin",
                sha256=voices_sha,
                file_format="npz-bin",
            ),
        ),
    )

    ok_usage = lambda _p: _DiskUsage(total=200 * 1024**3, used=100 * 1024**3, free=100 * 1024**3)  # noqa: E731
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        hashes = mod.pull_model_entry(
            entry,
            models_dir=models_dir,
            client=client,
            disk_usage_fn=ok_usage,
        )

    assert hashes["kokoro-82m-v1.0-onnx/kokoro-v1.0.onnx"] == onnx_sha
    assert hashes["kokoro-82m-v1.0-onnx/voices-v1.0.bin"] == voices_sha
    assert seen_ranges[0] == "bytes=20-"

    # Files are chmod 0444 read-only
    dest_onnx = models_dir / "kokoro-82m-v1.0-onnx/kokoro-v1.0.onnx"
    assert (dest_onnx.stat().st_mode & 0o777) == 0o444

    inv = mod.build_inventory([entry], models_dir, recorded_hashes=hashes)
    inv_path = mod.write_inventory(inv, status_dir)
    loaded = json.loads(inv_path.read_text(encoding="utf-8"))
    assert loaded["models"][0]["installed"] is True
    assert loaded["models"][0]["files"][0]["sha256"] == onnx_sha
