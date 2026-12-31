"""Phase 10 tests: HyperFrames offline CLI harness, AssetCacheManager, 720p proxy, scdet & OTIO."""

from __future__ import annotations

import errno
import json
import stat
from pathlib import Path

import pytest

from tests.fakes import make_sample_story_spec
from vi_automation.media import (
    MEASURE_MODES,
    OTIO_TIMELINE_SCHEMA,
    AlignedTranscript,
    AssetCacheManager,
    AudioFirstTimelineBuilder,
    BeatAudioInput,
    HyperFramesRenderOptions,
    HyperFramesRunner,
    RenderHostMode,
    UnsupportedRenderModeError,
    WordTimestamp,
    build_audio_first_compile_plan,
    build_review_proxy_720p_command,
    cosine_similarity,
    detect_shot_boundaries_command,
    export_compile_plan_to_otio,
    export_story_spec_to_otio,
    parse_beats_json,
    parse_catalog_json,
    parse_ffmpeg_scdet_output,
    parse_measure_json,
    parse_timeline_json,
    write_otio_file,
)
from vi_automation.schemas.story_spec import TargetFormat


class FakeSubprocessExecutor:
    def __init__(self, stdout: str = "{}", code: int = 0, stderr: str = "") -> None:
        self.stdout = stdout
        self.code = code
        self.stderr = stderr
        self.calls: list[list[str]] = []

    async def run(self, argv: list[str], *, cwd: Path | None = None) -> tuple[int, str, str]:
        self.calls.append(list(argv))
        return self.code, self.stdout, self.stderr


async def test_hyperframes_phase10_offline_cli_builders_and_parsers(tmp_path: Path) -> None:
    audio_wav = tmp_path / "bgm.wav"
    project_dir = tmp_path / "proj"
    rows_json = tmp_path / "rows.json"
    out_dir = tmp_path / "batch_out"
    patch_file = tmp_path / "patch.json"

    runner = HyperFramesRunner()

    beats_cmd = runner.build_beats_command(audio_wav, min_bpm=90, max_bpm=140)
    assert beats_cmd[2:5] == ["beats", str(audio_wav), "--json"]
    assert "--min-bpm" in beats_cmd and "--max-bpm" in beats_cmd
    parsed_beats = parse_beats_json(
        json.dumps({"bpm": 112.5, "beats": [0.53, 1.07, 1.6], "downbeats": [0.53], "duration": 30})
    )
    assert parsed_beats.bpm == 112.5
    assert parsed_beats.beat_timestamps_s == [0.53, 1.07, 1.6]

    for mode in MEASURE_MODES:
        cmd = runner.build_measure_command(project_dir, mode, threshold=0.35)
        assert cmd[2:5] == ["measure", mode, str(project_dir)]
        assert "--json" in cmd
        res = parse_measure_json(mode, json.dumps({"ok": True, "score": 0.91, mode: [{"t": 1.2}]}))
        assert res.mode == mode
        assert res.passed is True
        assert len(res.items) == 1

    # Timeline operations: move, trim, split, apply, undo
    move_cmd = runner.build_timeline_command(project_dir, "move", clip_id="b01", delta_s=0.25)
    assert move_cmd[2:4] == ["timeline", "move"]
    assert "--clip" in move_cmd and "--delta" in move_cmd

    trim_cmd = runner.build_timeline_command(
        project_dir, "trim", clip_id="b01", start_s=0.1, end_s=2.4
    )
    assert trim_cmd[2:4] == ["timeline", "trim"]

    split_cmd = runner.build_timeline_command(project_dir, "split", clip_id="b01", at_s=1.25)
    assert split_cmd[2:4] == ["timeline", "split"] and "--at" in split_cmd

    apply_cmd = runner.build_timeline_command(project_dir, "apply", patch_file=patch_file)
    assert apply_cmd[2:4] == ["timeline", "apply"] and "--patch" in apply_cmd

    undo_cmd = runner.build_timeline_command(project_dir, "undo")
    assert undo_cmd[2:4] == ["timeline", "undo"]

    tl_res = parse_timeline_json(
        "split", json.dumps({"applied": True, "affected_ids": ["b01_a", "b01_b"], "can_undo": True})
    )
    assert tl_res.operation == "split"
    assert tl_res.affected_ids == ["b01_a", "b01_b"]

    # media-treatment & grade-compare
    treat_cmd = runner.build_media_treatment_command(
        tmp_path / "in.mp4", tmp_path / "out.mp4", preset="cobalt-studio", intensity=0.85
    )
    assert treat_cmd[2] == "media-treatment" and "--preset" in treat_cmd

    cmp_cmd = runner.build_grade_compare_command(
        tmp_path / "a.mp4", tmp_path / "b.mp4", tmp_path / "sheet.png"
    )
    assert cmp_cmd[2] == "grade-compare"

    # catalog --on-device enforces strictly offline execution
    cat_cmd = runner.build_catalog_command("notification", category="alerts_hooks", limit=10)
    assert "--on-device" in cat_cmd and "--json" in cat_cmd
    with pytest.raises(ValueError, match="on_device=True"):
        runner.build_catalog_command("notification", on_device=False)

    entries = parse_catalog_json(
        json.dumps(
            {
                "results": [
                    {
                        "id": "frame-macos-notification",
                        "title": "macOS Notification",
                        "category": "alerts_hooks",
                        "score": 0.94,
                    }
                ]
            }
        )
    )
    assert len(entries) == 1
    assert entries[0].block_id == "frame-macos-notification"

    # render --batch enforces arm64 macOS --docker --gpu guard
    batch_cmd = runner.build_batch_render_command(
        project_dir,
        rows_json,
        out_dir,
        width=1080,
        height=1920,
        fps=60,
        options=HyperFramesRenderOptions(
            host_mode=RenderHostMode.MAC_NATIVE_GPU,
            use_docker=False,
            use_gpu=True,
            platform_system="Darwin",
            platform_machine="arm64",
        ),
    )
    assert "--batch" in batch_cmd and str(rows_json) in batch_cmd and "--fps" in batch_cmd

    with pytest.raises(UnsupportedRenderModeError):
        runner.build_batch_render_command(
            project_dir,
            rows_json,
            out_dir,
            width=1080,
            height=1920,
            options=HyperFramesRenderOptions(
                host_mode=RenderHostMode.TUF_DOCKER_NVENC,
                use_docker=True,
                use_gpu=True,
                platform_system="Darwin",
                platform_machine="arm64",
            ),
        )

    # Async executor round-trip
    exec_fake = FakeSubprocessExecutor(
        stdout=json.dumps({"bpm": 108.0, "beats": [0.0, 0.555], "downbeats": [0.0]})
    )
    async_runner = HyperFramesRunner(executor=exec_fake)
    beat_res = await async_runner.run_beats(audio_wav)
    assert beat_res.bpm == 108.0
    assert len(exec_fake.calls) == 1


def test_asset_cache_immutability_hardlink_lru_and_semantic_cooldown(tmp_path: Path) -> None:
    cache_dir = tmp_path / "asset-cache"
    bundle_dir = tmp_path / "render-bundle"

    # Small byte budget to test LRU eviction deterministically while protecting pinned entries.
    mgr = AssetCacheManager(cache_dir, max_bytes=2500)

    # 1. Pinned canon sheet (1000 bytes) — must survive LRU eviction.
    pinned_data = b"C" * 1000
    pinned = mgr.put_bytes(
        pinned_data,
        ext="png",
        asset_kind="character_sheet",
        license_code="ORIGINAL",
        commercial_cleared=True,
        embedding=[1.0, 0.0, 0.0, 0.0],
        accessed_ts=100.0,
    )
    assert pinned.is_pinned is True
    cached_file = mgr.abs_path_for(pinned.cache_rel_path)
    assert cached_file.exists()
    assert cached_file.parent.name == pinned.sha256[:2]
    assert cached_file.name == f"{pinned.sha256}.png"
    assert stat.S_IMODE(cached_file.stat().st_mode) == 0o444

    # 2. Hardlink materialization (0 duplicated bytes) + EXDEV fallback copy.
    hl_dest = bundle_dir / "hero.png"
    out_path, mode = mgr.materialize_into_bundle(
        pinned.sha256, hl_dest, episode_num=10, episode_id="ep-010"
    )
    assert mode == "hardlink"
    assert out_path.stat().st_ino == cached_file.stat().st_ino
    assert mgr.get(pinned.sha256).reuse_count == 1  # type: ignore[union-attr]

    def fail_exdev(_src: Path, _dst: Path) -> None:
        raise OSError(errno.EXDEV, "Cross-device link")

    cp_dest = bundle_dir / "hero_copy.png"
    out_copy, mode_copy = mgr.materialize_into_bundle(pinned.sha256, cp_dest, link_fn=fail_exdev)
    assert mode_copy == "copy"
    assert out_copy.read_bytes() == pinned_data

    # 3. Unpinned B-roll entries trigger LRU eviction when exceeding 2500 bytes.
    old_broll = mgr.put_bytes(
        b"A" * 1000,
        ext="mp4",
        asset_kind="broll_video",
        license_code="PEXELS",
        commercial_cleared=True,
        is_pinned=False,
        embedding=[0.0, 1.0, 0.0, 0.0],
        episode_num=5,
        episode_id="ep-005",
        accessed_ts=200.0,
    )
    new_broll = mgr.put_bytes(
        b"B" * 1000,
        ext="mp4",
        asset_kind="broll_video",
        license_code="PEXELS",
        commercial_cleared=True,
        is_pinned=False,
        embedding=[0.0, 0.99, 0.14, 0.0],
        episode_num=10,
        episode_id="ep-010",
        accessed_ts=300.0,
    )
    # Total would be 3000 > 2500 -> oldest UNPINNED (`old_broll`) evicted; pinned sheet kept!
    assert mgr.get(pinned.sha256) is not None
    assert mgr.get(old_broll.sha256) is None
    assert mgr.get(new_broll.sha256) is not None
    assert mgr.total_bytes() <= 2500

    # 4. Semantic lookup respects cosine >= 0.86, 5-episode cooldown & VSEC-39 commercial_cleared.
    query_vec = [0.0, 1.0, 0.1, 0.0]
    assert cosine_similarity(query_vec, [0.0, 0.99, 0.14, 0.0]) >= 0.86

    # Used in ep 10 -> blocked at ep 14 (gap=4 < 5)
    assert (
        mgr.find_semantic_match(
            query_vec, asset_kind="broll_video", current_episode_num=14, cooldown_episodes=5
        )
        is None
    )
    # Allowed at ep 15 (gap=5 >= 5)
    hit = mgr.find_semantic_match(
        query_vec, asset_kind="broll_video", current_episode_num=15, cooldown_episodes=5
    )
    assert hit is not None
    assert hit.entry.sha256 == new_broll.sha256
    assert hit.cosine_similarity >= 0.86

    # Un-cleared or VSEC-39 banned license entries are never returned
    mgr_big = AssetCacheManager(tmp_path / "cache-vsec", max_bytes=100_000)
    mgr_big.put_bytes(
        b"UNCLEARED",
        ext="mp4",
        asset_kind="broll_video",
        license_code="PEXELS",
        commercial_cleared=False,
        embedding=[1.0, 0.0, 0.0, 0.0],
    )
    mgr_big.put_bytes(
        b"BANNED_LIC",
        ext="mp4",
        asset_kind="broll_video",
        license_code="CC-BY-SA-4.0",
        commercial_cleared=True,
        embedding=[1.0, 0.0, 0.0, 0.0],
    )
    assert mgr_big.find_semantic_match([1.0, 0.0, 0.0, 0.0], asset_kind="broll_video") is None

    # Path traversal rejected
    with pytest.raises(ValueError, match="Path traversal"):
        mgr.abs_path_for("../../etc/passwd")


def test_review_proxy_720p_and_shot_boundary_detection_commands(tmp_path: Path) -> None:
    src = tmp_path / "master.mp4"
    proxy_v = tmp_path / "proxy-v.mp4"
    proxy_h = tmp_path / "proxy-h.mp4"

    cmd_v = build_review_proxy_720p_command(src, proxy_v, orientation="vertical")
    vf_v = cmd_v[cmd_v.index("-vf") + 1]
    assert "scale=720:1280" in vf_v
    assert "-crf" in cmd_v and cmd_v[cmd_v.index("-crf") + 1] == "26"
    assert "-r" in cmd_v and cmd_v[cmd_v.index("-r") + 1] == "30"
    assert "+faststart" in cmd_v
    assert "-map_metadata" in cmd_v and cmd_v[cmd_v.index("-map_metadata") + 1] == "0"

    cmd_h = build_review_proxy_720p_command(src, proxy_h, orientation="horizontal")
    vf_h = cmd_h[cmd_h.index("-vf") + 1]
    assert "scale=1280:720" in vf_h

    scdet_cmd = detect_shot_boundaries_command(src, backend="ffmpeg_scdet", threshold=14.0)
    assert "scdet=threshold=14.00:sc_pass=0" in scdet_cmd

    psd_cmd = detect_shot_boundaries_command(
        src, backend="pyscenedetect", threshold=27.0, output_csv=tmp_path / "scenes.csv"
    )
    assert psd_cmd[0] == "scenedetect"
    assert "detect-content" in psd_cmd
    assert str(tmp_path / "scenes.csv") in psd_cmd

    sample_stderr = (
        "[scdet @ 0x1] lavfi.scd.mafd: 15.20, lavfi.scd.score: 21.40, lavfi.scd.time: 3.400\n"
        "[scdet @ 0x1] lavfi.scd.mafd: 18.10, lavfi.scd.score: 34.80, lavfi.scd.time: 9.100\n"
    )
    cuts = parse_ffmpeg_scdet_output(sample_stderr, fps=30.0)
    assert len(cuts) == 2
    assert cuts[0].timestamp_s == 3.4 and cuts[0].frame == 102
    assert cuts[1].score == 34.8


def test_pure_python_otio_exporter_from_story_spec_and_compile_plan(tmp_path: Path) -> None:
    spec = make_sample_story_spec(episode_id="ep-otio-01")
    timeline = AudioFirstTimelineBuilder().build(
        episode_id=spec.episode_id,
        target_format=TargetFormat.YOUTUBE_SHORT,
        beat_inputs=[
            BeatAudioInput(
                beat_id=beat.beat_id,
                wav_path=str(tmp_path / f"{beat.beat_id}.wav"),
                raw_duration_s=beat.duration_hint_s,
                transcript=AlignedTranscript(
                    words=[
                        WordTimestamp(
                            word="Zero", start_s=0.0, end_s=0.4, speaker_id=beat.speaker_id
                        ),
                        WordTimestamp(
                            word="trust", start_s=0.45, end_s=0.9, speaker_id=beat.speaker_id
                        ),
                    ],
                    total_duration_s=beat.duration_hint_s,
                ),
                emphasis_words=["Zero"],
            )
            for beat in spec.beats
        ],
    )
    plan = build_audio_first_compile_plan(timeline=timeline, fps=60)

    otio_doc = export_story_spec_to_otio(
        spec,
        audio_first_plan=plan,
        media_paths={spec.beats[0].beat_id: tmp_path / "beat1.mp4"},
        voiceover_path=tmp_path / "vo.wav",
        bgm_path=tmp_path / "bgm.wav",
    )
    assert otio_doc["OTIO_SCHEMA"] == OTIO_TIMELINE_SCHEMA
    assert otio_doc["global_start_time"]["OTIO_SCHEMA"] == "RationalTime.1"
    assert otio_doc["global_start_time"]["rate"] == 60.0
    assert otio_doc["tracks"]["OTIO_SCHEMA"] == "Stack.1"

    track_names = [t["name"] for t in otio_doc["tracks"]["children"]]
    assert "V1 - Visuals" in track_names
    assert "A1 - Voiceover" in track_names
    assert "A3 - BGM Underscore" in track_names
    first_clip = otio_doc["tracks"]["children"][0]["children"][0]
    assert first_clip["OTIO_SCHEMA"] == "Clip.1"
    assert first_clip["media_reference"]["OTIO_SCHEMA"] == "ExternalReference.1"
    assert first_clip["media_reference"]["target_url"].startswith("file://")

    plan_doc = export_compile_plan_to_otio(plan, title="Direct Plan Export")
    assert plan_doc["OTIO_SCHEMA"] == OTIO_TIMELINE_SCHEMA
    assert plan_doc["metadata"]["vi_automation"]["fps"] == 60

    out_otio = write_otio_file(otio_doc, tmp_path / "ep-otio-01.otio")
    assert out_otio.exists()
    reloaded = json.loads(out_otio.read_text(encoding="utf-8"))
    assert reloaded["OTIO_SCHEMA"] == "Timeline.1"
    assert reloaded["metadata"]["vi_automation"]["episode_id"] == "ep-otio-01"
