"""Tests for EBU R128 mastering (C2PA preservation), 5-layer QA probe, dHash, and U9/U10 packs."""

from __future__ import annotations

import json
import struct
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from tests.fakes import make_sample_story_spec
from vi_automation.media.mastering import (
    AudioMasteringRunner,
    MetadataStripForbiddenError,
    assert_metadata_preserved,
    build_ducking_filter,
    build_loudnorm_pass2_command,
    parse_loudnorm_json,
)
from vi_automation.media.qa_probe import (
    FiveLayerQAGate,
    check_visual_recycling,
    compute_image_dhash,
    hamming_distance,
    has_faststart_moov_before_mdat,
    parse_ffprobe_json,
    parse_hyperframes_check_json,
)
from vi_automation.media.thumbnails import (
    ThumbnailVariantKind,
    build_instagram_carousel_pack,
    build_thumbnail_ab_pack,
    score_frame_image,
    select_top_keyframes,
)

SAMPLE_PASS1_STDERR = """
[Parsed_loudnorm_0 @ 0x1]
{
    "input_i" : "-18.42",
    "input_tp" : "-2.10",
    "input_lra" : "7.20",
    "input_thresh" : "-28.80",
    "output_i" : "-14.01",
    "output_tp" : "-1.00",
    "output_lra" : "6.80",
    "output_thresh" : "-24.50",
    "normalization_type" : "dynamic",
    "target_offset" : "0.12"
}
"""


class _FakeFFmpegExecutor:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    async def run(self, argv: list[str], *, cwd: Path | None = None) -> tuple[int, str, str]:
        self.calls.append(argv)
        if len(self.calls) == 1:
            return 0, "", SAMPLE_PASS1_STDERR
        return 0, "", ""


def _write_fake_mp4(path: Path, *, faststart: bool = True) -> Path:
    ftyp = struct.pack(">I4s", 16, b"ftyp") + b"isom\x00\x00\x02\x00"
    moov = struct.pack(">I4s", 16, b"moov") + b"\x00" * 8
    mdat = struct.pack(">I4s", 24, b"mdat") + b"\x11" * 16
    body = ftyp + (moov + mdat if faststart else mdat + moov)
    path.write_bytes(body)
    return path


async def test_two_pass_ebu_r128_mastering_preserves_c2pa_metadata(tmp_path: Path) -> None:
    measurements = parse_loudnorm_json(SAMPLE_PASS1_STDERR)
    assert measurements.input_i == pytest.approx(-18.42)
    assert measurements.target_offset == pytest.approx(0.12)

    duck = build_ducking_filter()
    assert "sidechaincompress" in duck

    # VD17 guard blocks metadata stripping attempts
    strip_val = str(-1)
    bad_argv = ["ffmpeg", "-i", "in.mp4", "-map_metadata", strip_val, "out.mp4"]
    with pytest.raises(MetadataStripForbiddenError):
        assert_metadata_preserved(bad_argv)

    # Audio bitrate < 192 kbps is rejected
    with pytest.raises(ValueError, match="192 kbps"):
        build_loudnorm_pass2_command(
            tmp_path / "in.mp4", tmp_path / "out.mp4", measurements, audio_bitrate_kbps=128
        )

    exec_fake = _FakeFFmpegExecutor()
    runner = AudioMasteringRunner(executor=exec_fake)
    result = await runner.master_mp4(
        tmp_path / "raw.mp4",
        tmp_path / "master.mp4",
        bgm_wav=tmp_path / "bgm.wav",
    )
    assert result.metadata_preserved is True
    assert result.faststart_enabled is True
    assert len(exec_fake.calls) == 2

    p2 = exec_fake.calls[1]
    assert "-c:v" in p2 and p2[p2.index("-c:v") + 1] == "copy"
    assert "-b:a" in p2 and p2[p2.index("-b:a") + 1] == "192k"
    assert "-ar" in p2 and p2[p2.index("-ar") + 1] == "48000"
    assert "-movflags" in p2 and p2[p2.index("-movflags") + 1] == "+faststart"
    assert "-map_metadata" in p2 and p2[p2.index("-map_metadata") + 1] == "0"
    assert "sidechaincompress" in " ".join(p2)
    assert "linear=true" in " ".join(p2)


def test_five_layer_qa_probe_faststart_dhash_and_disclosure(tmp_path: Path) -> None:
    # Faststart atom inspection
    fast_mp4 = _write_fake_mp4(tmp_path / "fast.mp4", faststart=True)
    slow_mp4 = _write_fake_mp4(tmp_path / "slow.mp4", faststart=False)
    assert has_faststart_moov_before_mdat(fast_mp4) is True
    assert has_faststart_moov_before_mdat(slow_mp4) is False

    # HyperFrames check JSON parsing
    hf_ok = parse_hyperframes_check_json(
        json.dumps(
            {"passed": True, "errors": [], "warnings": [], "checks": {"safe_zone_passed": True}}
        )
    )
    assert hf_ok.passed is True
    hf_bad = parse_hyperframes_check_json(
        {"passed": True, "errors": [{"message": "sweep_static detected on frame 45"}]}
    )
    assert hf_bad.passed is False and hf_bad.sweep_static_failed is True

    # Pillow dHash & visual recycling check across last 30 episodes
    img_a = Image.new("RGB", (128, 128), color=(15, 25, 45))
    draw_a = ImageDraw.Draw(img_a)
    draw_a.rectangle([10, 10, 60, 118], fill=(240, 220, 40))
    draw_a.line([0, 0, 127, 127], fill=(255, 255, 255), width=5)

    img_b = Image.new("RGB", (128, 128), color=(230, 230, 230))
    draw_b = ImageDraw.Draw(img_b)
    draw_b.ellipse([20, 40, 110, 110], fill=(10, 20, 80))

    hash_a = compute_image_dhash(img_a)
    hash_b = compute_image_dhash(img_b)
    assert hamming_distance(hash_a, hash_a) == 0
    assert hamming_distance(hash_a, hash_b) >= 8

    is_orig_dup, dist_dup = check_visual_recycling(hash_a, [hash_a])
    assert is_orig_dup is False and dist_dup == 0
    is_orig_fresh, _ = check_visual_recycling(hash_b, [hash_a])
    assert is_orig_fresh is True

    # Full 5-layer QA evaluation
    ffprobe_payload = {
        "format": {"duration": "45.0"},
        "streams": [
            {
                "codec_type": "video",
                "codec_name": "h264",
                "pix_fmt": "yuv420p",
                "width": 1080,
                "height": 1920,
            },
            {
                "codec_type": "audio",
                "codec_name": "aac",
                "sample_rate": "48000",
                "bit_rate": "192000",
            },
        ],
    }
    metrics = parse_ffprobe_json(
        ffprobe_payload,
        lufs_integrated=-14.1,
        true_peak_dbtp=-1.2,
        max_silence_s=0.8,
        faststart_enabled=has_faststart_moov_before_mdat(fast_mp4),
    )

    spec = make_sample_story_spec(episode_id="ep-qa-1", contains_realistic_synthetic_media=True)
    qa_gate = FiveLayerQAGate()
    report = qa_gate.evaluate_from_probes(
        spec=spec,
        mp4_path=fast_mp4,
        hyperframes_check=hf_ok,
        ffprobe_metrics=metrics,
        candidate_frame_hash=hash_b,
        recent_frame_hashes=[hash_a],
    )
    assert report.passed is True
    assert report.disclosure_required is True
    assert report.faststart_enabled is True
    assert len(report.artifact_sha256) == 64

    # Recycled visual frame hash fails Layer 5
    recycled_report = qa_gate.evaluate_from_probes(
        spec=spec,
        mp4_path=fast_mp4,
        hyperframes_check=hf_ok,
        ffprobe_metrics=metrics,
        candidate_frame_hash=hash_a,
        recent_frame_hashes=[hash_a],
    )
    assert recycled_report.passed is False

    # Out-of-spec LUFS (-20.0) fails Layer 3
    bad_lufs = metrics.model_copy(update={"lufs_integrated": -20.0})
    bad_lufs_report = qa_gate.evaluate_from_probes(
        spec=spec,
        mp4_path=fast_mp4,
        hyperframes_check=hf_ok,
        ffprobe_metrics=bad_lufs,
    )
    assert bad_lufs_report.passed is False


def test_thumbnails_keyframe_scorer_ab_pack_and_ig_carousel(tmp_path: Path) -> None:
    flat_frame = tmp_path / "flat.png"
    Image.new("RGB", (320, 180), color=(120, 120, 120)).save(flat_frame)

    sharp_frame = tmp_path / "sharp.png"
    img = Image.new("RGB", (320, 180), color=(20, 30, 50))
    draw = ImageDraw.Draw(img)
    for x in range(10, 310, 20):
        draw.rectangle([x, 20, x + 10, 160], fill=(245, 245, 245))
    img.save(sharp_frame)

    assert (
        score_frame_image(sharp_frame).composite_score
        > score_frame_image(flat_frame).composite_score
    )

    top = select_top_keyframes([flat_frame, sharp_frame], top_k=2)
    assert top[0].frame_path == str(sharp_frame)

    pack = build_thumbnail_ab_pack(
        episode_id="ep-thumb-1",
        title="How Sandboxes Defeat Prompt Injections",
        keyframes=top,
        key_stat_badge="0% LEAKS",
    )
    assert len(pack.variants) == 3
    assert {v.kind for v in pack.variants} == {
        ThumbnailVariantKind.CURIOSITY_GAP,
        ThumbnailVariantKind.BOLD_STAT_DIAGRAM,
        ThumbnailVariantKind.DRAMATIC_CONTRAST,
    }
    assert all(v.max_file_bytes <= 2_000_000 for v in pack.variants)

    carousel = build_instagram_carousel_pack(
        episode_id="ep-thumb-1",
        title="How Sandboxes Defeat Prompt Injections",
        key_takeaways=[
            "Zero-network containers stop exfiltration.",
            "CaMeL removes tools from Reader.",
        ],
        archify_still_svgs=[tmp_path / "arch.still.svg"],
        keyframe_paths=[sharp_frame, flat_frame],
        attributions=["Data: OWID (CC BY 4.0)"],
    )
    assert len(carousel.slides) == 4
    assert carousel.slides[0].width == 1080 and carousel.slides[0].height == 1350
    assert "CC BY 4.0" in carousel.slides[-1].body_text
