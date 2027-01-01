"""Unit tests for Phase 14 Audio-First 3D Stage-Blocking DSL & Cinematography Validator."""

from __future__ import annotations

import json
from typing import Any

import pytest
from pydantic import ValidationError

from vi_automation.pipeline.cinema_director import (
    STUDIO_STYLE_BLUEPRINTS,
    CinemaWritersRoom,
    build_deterministic_cinema_plan,
)
from vi_automation.pipeline.stage_blocking import (
    SET_ANCHORS,
    CharacterStageAction,
    DiegeticBrandSpec,
    EpisodeBlockingDSL,
    PropStageAction,
    ShotBlockingSpec,
    build_deterministic_stage_blocking,
    validate_and_fix_blocking,
)


def test_stage_blocking_schemas_enforce_strict_enums_and_set_anchors() -> None:
    assert set(SET_ANCHORS.keys()) == {
        "set_living_room_warm",
        "set_airplane_cabin",
        "set_world_map_aerial",
        "set_office_desk",
        "set_street_sidewalk",
        "set_studio_limbo",
    }

    brand = DiegeticBrandSpec(text="V&I FILMS!! <script>", placement="clock_dial")
    assert brand.text == "V&I FILMS script"

    # Extra unknown field forbidden
    with pytest.raises(ValidationError):
        ShotBlockingSpec(
            shot_id="shot_01",
            beat_id="beat-01",
            start_s=0.0,
            end_s=2.5,
            set_id="set_studio_limbo",
            focus_target="char_host",
            raw_xyz=(1, 2, 3),  # type: ignore[call-arg]
        )


def test_validate_and_fix_blocking_prevents_collisions_repeats_and_enforces_180_rule() -> None:
    raw = EpisodeBlockingDSL(
        episode_id="ep-val-01",
        title="Two-Person Dialogue Test",
        studio_style="character_story_3d",
        shots=[
            ShotBlockingSpec(
                shot_id="shot_01",
                beat_id="beat-01",
                start_s=0.0,
                end_s=2.5,
                set_id="set_living_room_warm",
                camera_shot_type="ots_right",
                focus_target="char_a",
                characters=[
                    CharacterStageAction(
                        character_id="char_a",
                        position_anchor="nonexistent_anchor",
                        speaks=True,
                    ),
                    CharacterStageAction(
                        character_id="char_b",
                        rig="stylized_female_a",
                        position_anchor="sofa_left",  # collides with remapped char_a
                        speaks=False,
                    ),
                ],
                props=[
                    PropStageAction(
                        prop_id="prop_gift_1",
                        asset_type="gift_box",
                        position_anchor="bad_prop_anchor",
                    )
                ],
            ),
            # Consecutive overlapping timing + alternating speaker on same shot_type
            ShotBlockingSpec(
                shot_id="shot_02",
                beat_id="beat-02",
                start_s=1.0,  # overlaps shot_01!
                end_s=1.0,  # non-positive duration!
                set_id="set_living_room_warm",
                camera_shot_type="ots_right",  # violates 180-deg reverse-shot rule
                focus_target="char_b",
                characters=[
                    CharacterStageAction(
                        character_id="char_a",
                        position_anchor="sofa_left",
                        speaks=False,
                    ),
                    CharacterStageAction(
                        character_id="char_b",
                        rig="stylized_female_a",
                        position_anchor="sofa_right",
                        speaks=True,
                    ),
                ],
            ),
            # Exact repeat of (camera_shot_type, focus_target) for same speaker
            ShotBlockingSpec(
                shot_id="shot_03",
                beat_id="beat-03",
                start_s=4.0,
                end_s=6.5,
                set_id="set_living_room_warm",
                camera_shot_type="ots_left",
                focus_target="char_b",
                characters=[
                    CharacterStageAction(
                        character_id="char_a",
                        position_anchor="sofa_left",
                        speaks=False,
                    ),
                    CharacterStageAction(
                        character_id="char_b",
                        rig="stylized_female_a",
                        position_anchor="sofa_right",
                        speaks=True,
                    ),
                ],
            ),
        ],
    )

    fixed = validate_and_fix_blocking(raw)
    s1, s2, s3 = fixed.shots

    # Anchors valid and non-colliding
    valid_lr = SET_ANCHORS["set_living_room_warm"]
    assert s1.characters[0].position_anchor in valid_lr
    assert s1.characters[1].position_anchor in valid_lr
    assert s1.characters[0].position_anchor != s1.characters[1].position_anchor
    assert s1.props[0].position_anchor in valid_lr

    # Monotonic non-overlapping timings
    assert s1.end_s > s1.start_s
    assert s2.start_s >= s1.end_s
    assert s2.end_s > s2.start_s
    assert s3.start_s >= s2.end_s

    # 180-deg shot-reverse-shot enforced on alternating speakers (s1 -> s2)
    assert s2.camera_shot_type in {"ots_left", "close_up_face"}
    assert (s2.camera_shot_type, s2.focus_target) != (s1.camera_shot_type, s1.focus_target)
    # Zero consecutive identical (camera_shot_type, focus_target)
    assert (s3.camera_shot_type, s3.focus_target) != (s2.camera_shot_type, s2.focus_target)


def test_deterministic_explainer_3d_new_years_eve_map_clock_treadmill() -> None:
    beats = [
        {
            "beat_id": "beat-01",
            "narration": "If you fly west from Buffalo on New Year's Eve, you chase midnight.",
        },
        {
            "beat_id": "beat-02",
            "narration": "Watch the cabin clock tick toward 11:59 before crossing the border.",
        },
        {
            "beat_id": "beat-03",
            "narration": "Now imagine running a full mile on a treadmill down the airplane aisle.",
        },
        {
            "beat_id": "beat-04",
            "narration": "You cross the next time zone and celebrate midnight twice in one night!",
        },
    ]
    timings = [
        {"beat_id": f"beat-{i + 1:02d}", "start_sec": i * 2.5, "end_sec": (i + 1) * 2.5}
        for i in range(4)
    ]

    dsl = build_deterministic_stage_blocking(
        episode_id="ep-nye-01",
        title="How To Extend New Year's Eve Across Time Zones",
        studio_style="explainer_3d",
        beats=beats,
        beat_timings=timings,
        cast_preset="explainer_mannequin",
        diegetic_brand_text="V&I FILMS",
    )

    assert dsl.schema_version == "3.0"
    assert dsl.render_mode == "stage_3d"
    assert len(dsl.shots) == 4

    # Shot 1: World map aerial + Buffalo pin + jet_airliner
    assert dsl.shots[0].set_id == "set_world_map_aerial"
    prop_types_0 = {p.asset_type for p in dsl.shots[0].props}
    assert {"map_pin", "jet_airliner"} <= prop_types_0
    pin_prop = next(p for p in dsl.shots[0].props if p.asset_type == "map_pin")
    assert pin_prop.label_text == "Buffalo"

    # Shot 2: Macro wall clock with diegetic brand text
    assert dsl.shots[1].camera_shot_type == "macro_prop"
    clock_prop = dsl.shots[1].props[0]
    assert clock_prop.asset_type == "wall_clock"
    assert clock_prop.motion == "clock_fast_forward"
    assert clock_prop.diegetic_brand is not None
    assert clock_prop.diegetic_brand.text == "V&I FILMS"

    # Shot 3: Airplane cabin + treadmill + explainer_mannequin running
    assert dsl.shots[2].set_id == "set_airplane_cabin"
    assert dsl.shots[2].props[0].asset_type == "treadmill"
    assert dsl.shots[2].props[0].motion == "belt_scroll"
    assert dsl.shots[2].characters[0].rig == "explainer_mannequin"
    assert dsl.shots[2].characters[0].action_clip == "run_treadmill"

    # Shot 4: Celebration arms up + varied camera angle vs Shot 3
    assert dsl.shots[3].characters[0].action_clip == "celebrate_arms_up"
    assert (dsl.shots[3].camera_shot_type, dsl.shots[3].focus_target) != (
        dsl.shots[2].camera_shot_type,
        dsl.shots[2].focus_target,
    )


def test_deterministic_character_story_3d_gift_handoff_and_lipsync_refs() -> None:
    beats = [
        {
            "beat_id": "beat-01",
            "speaker_id": "narrator",
            "narration": "I told her we were only doing one small holiday surprise this year.",
        },
        {
            "beat_id": "beat-02",
            "speaker_id": "challenger",
            "narration": "Wait, why are you hiding a giant wrapped gift box behind the couch?",
        },
        {
            "beat_id": "beat-03",
            "speaker_id": "narrator",
            "narration": (
                "Because I hand over the first box before she notices the second surprise!"
            ),
        },
        {
            "beat_id": "beat-04",
            "speaker_id": "challenger",
            "narration": "Wait—what is inside?! You secretly planned an entire day of surprises!",
        },
    ]
    timings = [
        {"beat_id": f"beat-{i + 1:02d}", "start_sec": i * 3.0, "end_sec": (i + 1) * 3.0}
        for i in range(4)
    ]

    dsl = build_deterministic_stage_blocking(
        episode_id="ep-story-01",
        title="An Entire Day Of Holiday Surprises",
        studio_style="character_story_3d",
        beats=beats,
        beat_timings=timings,
        diegetic_brand_text="V&I",
    )

    assert len(dsl.shots) == 4
    for shot in dsl.shots:
        assert shot.set_id == "set_living_room_warm"
        assert len(shot.characters) == 2
        assert shot.characters[0].rig == "stylized_male_a"
        assert shot.characters[1].rig == "stylized_female_a"
        assert shot.characters[0].outfit == "holiday_sweater"
        assert shot.audio_track_ref == f"beat_{shot.beat_id}.wav"
        assert any(c.speaks for c in shot.characters)

    # Gift handoff shot uses transfer_charA_to_charB + hand_over_object / receive_object
    handoff = dsl.shots[2]
    assert handoff.characters[0].action_clip == "hand_over_object"
    assert handoff.characters[1].action_clip == "receive_object"
    gift = next(p for p in handoff.props if p.asset_type == "gift_box")
    assert gift.motion == "transfer_charA_to_charB"
    assert gift.attach_from_character == "char_a"
    assert gift.attach_to_character == "char_b"

    # Zero back-to-back identical (camera_shot_type, focus_target)
    for prev, curr in zip(dsl.shots, dsl.shots[1:], strict=False):
        assert (prev.camera_shot_type, prev.focus_target) != (
            curr.camera_shot_type,
            curr.focus_target,
        )


def test_cinema_writers_room_compile_stage_blocking_uses_structured_outputs_and_unloads() -> None:
    assert "explainer_3d" in STUDIO_STYLE_BLUEPRINTS
    assert "character_story_3d" in STUDIO_STYLE_BLUEPRINTS
    assert STUDIO_STYLE_BLUEPRINTS["explainer_3d"].visual_engine_mix == ("blender_3d",)
    assert STUDIO_STYLE_BLUEPRINTS["character_story_3d"].visual_engine_mix == ("blender_3d",)

    # Also verify deterministic cinema plans support both new styles cleanly
    for style in ("explainer_3d", "character_story_3d"):
        plan = build_deterministic_cinema_plan(
            title="How Time Zones Extend New Year's Eve",
            studio_style=style,
        )
        assert plan.studio_style == style
        assert all(b.visual_engine == "blender_3d" for b in plan.beats)

    beats = [
        {
            "beat_id": "beat-01",
            "speaker_id": "narrator",
            "narration": "Look at Buffalo on the map.",
        },
        {"beat_id": "beat-02", "speaker_id": "narrator", "narration": "The clock hits 11:59 now."},
    ]
    timings = [
        {"beat_id": "beat-01", "start_sec": 0.0, "end_sec": 2.4},
        {"beat_id": "beat-02", "start_sec": 2.4, "end_sec": 4.8},
    ]

    sample_valid = build_deterministic_stage_blocking(
        episode_id="ep-so-01",
        title="Time Zone Chase",
        studio_style="explainer_3d",
        beats=beats,
        beat_timings=timings,
    )
    chat_calls: list[dict[str, Any]] = []
    unload_calls: list[dict[str, Any]] = []

    def fake_get(path: str, timeout_s: float) -> dict[str, Any]:
        return {"models": [{"name": "qwen3.5:9b"}, {"name": "gemma4:e4b"}]}

    def fake_post(path: str, payload: dict[str, Any], timeout_s: float) -> dict[str, Any]:
        if path == "/api/generate":
            unload_calls.append(payload)
            return {"done": True}
        chat_calls.append(payload)
        return {"message": {"content": json.dumps(sample_valid.model_dump())}}

    room = CinemaWritersRoom(
        ollama_base_url="http://techradar-ollama-guard-1:11435",
        get_json=fake_get,
        post_json=fake_post,
        blackout_checker=lambda: False,
    )
    result = room.compile_stage_blocking(
        episode_id="ep-so-01",
        title="Time Zone Chase",
        studio_style="explainer_3d",
        beats=beats,
        beat_timings=timings,
        diegetic_brand_text="V&I",
    )

    assert isinstance(result, EpisodeBlockingDSL)
    assert len(result.shots) == 2
    assert len(chat_calls) == 1
    # Verify Ollama Structured Outputs JSON schema dict was sent in `format`
    assert isinstance(chat_calls[0]["format"], dict)
    assert "properties" in chat_calls[0]["format"]
    assert "shots" in chat_calls[0]["format"]["properties"]
    assert chat_calls[0]["keep_alive"] == 0
    # Explicit VRAM unload called in finally block
    assert any(u.get("keep_alive") == 0 for u in unload_calls)

    # During VSEC-40 GPU blackout, skips Ollama completely and returns deterministic blocking
    blackout_room = CinemaWritersRoom(
        ollama_base_url="http://127.0.0.1:11435",
        post_json=lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("must not call")),
        blackout_checker=lambda: True,
    )
    bo_result = blackout_room.compile_stage_blocking(
        episode_id="ep-so-bo",
        title="Blackout Fallback",
        studio_style="character_story_3d",
        beats=beats,
        beat_timings=timings,
    )
    assert bo_result.schema_version == "3.0"
    assert len(bo_result.shots) == 2
