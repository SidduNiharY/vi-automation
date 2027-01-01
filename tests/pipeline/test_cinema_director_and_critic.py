"""Unit tests for Phase 12 5-Pass Cinema Writers' Room & Viral Studio Critic (U33)."""

from __future__ import annotations

import json
from typing import Any

from vi_automation.pipeline.cinema_director import (
    STUDIO_STYLE_BLUEPRINTS,
    CinemaBeat,
    CinemaScriptPlan,
    CinemaWritersRoom,
    Scene3DChoreography,
    StudioStyleId,
    build_deterministic_cinema_plan,
    select_best_ollama_models,
)
from vi_automation.pipeline.viral_critic import (
    PASS_SCORE_THRESHOLD,
    evaluate_viral_script,
)


def _sample_high_craft_beats(count: int = 12) -> list[dict[str, Any]]:
    plan = build_deterministic_cinema_plan(
        title="How Zero-Trust Sandboxes Stop Rogue Agents",
        studio_style="zack_3d",
        target_format="short_9x16",
        selected_hook="One leaked token breaks 90% of AI agents in under two seconds.",
    )
    return [b.model_dump() for b in plan.beats[:count]]


def test_select_best_ollama_models_prefers_qwen9b_and_gemma_e4b() -> None:
    showrunner, critic = select_best_ollama_models(
        {"qwen3.5:4b", "qwen3.5:9b", "gemma4:e2b-it-qat", "gemma4:e4b"}
    )
    assert showrunner == "qwen3.5:9b"
    assert critic == "gemma4:e4b"

    # Graceful fallback when only smaller tags exist
    s2, c2 = select_best_ollama_models({"qwen3.5:4b", "gemma4:e2b-it-qat"})
    assert s2 == "qwen3.5:4b"
    assert c2 == "gemma4:e2b-it-qat"


def test_deterministic_cinema_plans_score_above_85_across_all_studio_styles() -> None:
    styles: tuple[StudioStyleId, ...] = (
        "auto_mix",
        "zack_3d",
        "fern_mystery",
        "kurzgesagt_visual",
        "cinematic_thriller",
    )
    for style in styles:
        plan = build_deterministic_cinema_plan(
            title="Why a 6 GB Laptop GPU Can Outperform Cloud Renderers",
            studio_style=style,
            target_format="short_9x16",
        )
        assert plan.score_track == STUDIO_STYLE_BLUEPRINTS[style].score_track
        assert len(plan.beats) == 12
        assert plan.viral_critic_report is not None
        assert plan.viral_critic_report.passed is True
        assert plan.viral_critic_report.total_score >= 85
        assert plan.viral_critic_report.has_slideshow_violation is False
        assert any(b.music_state == "silence_drop" for b in plan.beats)

    # Mini-film format generates 24 beats
    mini_film = build_deterministic_cinema_plan(
        title="The Orbital Tether Anomaly",
        studio_style="fern_mystery",
        target_format="mini_film_16x9",
    )
    assert len(mini_film.beats) == 24
    assert mini_film.viral_critic_report is not None
    assert mini_film.viral_critic_report.passed is True


def test_viral_critic_rejects_greetings_slideshows_ai_cliches_and_outro_filler() -> None:
    bad_plan = {
        "title": "Generic Tech Summary",
        "studio_style": "auto_mix",
        "target_format": "short_9x16",
        "beats": [
            {
                "beat_id": f"beat-{i + 1:02d}",
                "act": "mystery",
                "speaker_id": "narrator",
                "narration": (
                    "Hey guys, welcome back! In this video let's dive in and delve into a "
                    "game changer."
                    if i == 0
                    else (
                        "In conclusion, don't forget to like and subscribe for more!"
                        if i == 5
                        else "Here is another unrelated fact about computers."
                    )
                ),
                "visual_engine": "text_slide" if i % 2 == 0 else "card_only",
                "scene_3d": None,
                "sfx_cue": "none",
                "music_state": "pulse",
                "target_duration_sec": 6.5,
            }
            for i in range(6)
        ],
    }

    report = evaluate_viral_script(bad_plan)
    assert report.passed is False
    assert report.has_slideshow_violation is True
    assert report.total_score < 40
    assert report.hook_shock == 0
    assert "delve into" in report.cliche_hits
    assert "game changer" in report.cliche_hits
    assert "in conclusion" in report.cliche_hits
    assert any("ZERO-SLIDESHOW" in item for item in report.rewrite_instructions)
    assert any("like and subscribe" in item for item in report.rewrite_instructions)
    assert any("silence_drop" in item for item in report.rewrite_instructions)


def test_viral_critic_hard_fails_slideshow_even_if_script_is_otherwise_strong() -> None:
    good = build_deterministic_cinema_plan(
        title="Inside a Quantum Trap",
        studio_style="kurzgesagt_visual",
        target_format="short_9x16",
    )
    mutated = good.model_dump()
    mutated["beats"][3]["visual_engine"] = "text_slide"

    report = evaluate_viral_script(mutated)
    assert report.has_slideshow_violation is True
    assert report.passed is False


def test_cinema_writers_room_runs_5_passes_and_rewrites_weak_draft_to_pass() -> None:
    good_beats = _sample_high_craft_beats(12)
    # Build a weak first draft (greeting in Beat 0, no silence_drop, AI cliché)
    weak_beats = [dict(b) for b in good_beats[:10]]
    weak_beats[0] = {
        **weak_beats[0],
        "narration": "Hey guys, in this video let's dive in and delve into this game changer!",
    }
    for b in weak_beats:
        if b["music_state"] == "silence_drop":
            b["music_state"] = "pulse"
        b["sfx_cue"] = "none"

    calls: list[dict[str, Any]] = []
    chat_step = {"idx": 0}

    def fake_get(path: str, timeout_s: float) -> dict[str, Any]:
        assert path == "/api/tags"
        return {
            "models": [
                {"name": "qwen3.5:9b"},
                {"name": "qwen3.5:4b"},
                {"name": "gemma4:e4b"},
            ]
        }

    def fake_post(path: str, payload: dict[str, Any], timeout_s: float) -> dict[str, Any]:
        assert path == "/api/chat"
        assert payload["keep_alive"] == 0
        assert payload["format"] == "json"
        assert payload["think"] is False
        calls.append(payload)
        step = chat_step["idx"]
        chat_step["idx"] += 1

        if step == 0:
            # Pass 1: Causal arc
            return {
                "message": {
                    "content": json.dumps(
                        {
                            "premise": "Zero-trust sandboxes stop secret exfiltration.",
                            "causal_chain": [
                                "hook",
                                "mystery",
                                "escalation",
                                "climax",
                                "twist_loop",
                            ],
                        }
                    )
                }
            }
        if step == 1:
            # Pass 2-4 draft (weak on purpose -> triggers critic + rewrite)
            return {"message": {"content": json.dumps({"beats": weak_beats})}}
        if step == 2:
            # Cross-family Gemma 4 critic feedback
            assert payload["model"] == "gemma4:e4b"
            return {
                "message": {
                    "content": json.dumps(
                        {"rewrite_notes": ["Remove greeting and add silence_drop before twist."]}
                    )
                }
            }
        # Rewrite pass by Showrunner -> high-craft beats
        assert payload["model"] == "qwen3.5:9b"
        return {"message": {"content": json.dumps({"beats": good_beats})}}

    room = CinemaWritersRoom(
        ollama_base_url="http://techradar-ollama-guard-1:11435",
        get_json=fake_get,
        post_json=fake_post,
        blackout_checker=lambda: False,
    )
    plan = room.compile_script(
        title="How Zero-Trust Sandboxes Stop Rogue Agents",
        studio_style="zack_3d",
        target_format="short_9x16",
        selected_hook=None,
    )

    assert plan.director_model == "qwen3.5:9b"
    assert plan.critic_model == "gemma4:e4b"
    assert plan.rewrite_passes == 1
    assert plan.viral_critic_report is not None
    assert plan.viral_critic_report.passed is True
    assert plan.viral_critic_report.total_score >= PASS_SCORE_THRESHOLD
    assert len(calls) == 4


def test_cinema_writers_room_honors_blackout_and_falls_back_cleanly() -> None:
    post_called = False

    def fail_if_called(path: str, payload: dict[str, Any], timeout_s: float) -> dict[str, Any]:
        nonlocal post_called
        post_called = True
        raise AssertionError("Ollama must not be called during VSEC-40 GPU blackout")

    room = CinemaWritersRoom(
        ollama_base_url="http://127.0.0.1:11435",
        post_json=fail_if_called,
        blackout_checker=lambda: True,
    )
    plan = room.compile_script(
        title="Inside the Deep Ocean Trench",
        studio_style="fern_mystery",
        target_format="short_9x16",
    )
    assert post_called is False
    assert isinstance(plan, CinemaScriptPlan)
    assert len(plan.beats) == 12
    assert isinstance(plan.beats[0], CinemaBeat)
    assert isinstance(plan.beats[0].scene_3d, Scene3DChoreography)
    assert plan.viral_critic_report is not None
    assert plan.viral_critic_report.total_score >= 85


def test_cinema_writers_room_warm_session_unloads_and_retries_invalid_json() -> None:
    good_beats = _sample_high_craft_beats(12)
    chat_calls: list[dict[str, Any]] = []
    unload_calls: list[dict[str, Any]] = []
    attempt = {"idx": 0}

    def fake_get(path: str, timeout_s: float) -> dict[str, Any]:
        return {"models": [{"name": "qwen3.5:9b"}, {"name": "gemma4:e4b"}]}

    def fake_post(path: str, payload: dict[str, Any], timeout_s: float) -> dict[str, Any]:
        if path == "/api/generate":
            unload_calls.append(payload)
            return {"done": True}
        chat_calls.append(payload)
        step = attempt["idx"]
        attempt["idx"] += 1
        if step == 0:
            # Pass 1: Story arc + continuity bible
            return {
                "message": {
                    "content": json.dumps(
                        {
                            "premise": "Inside a failing turbofan jet engine blade.",
                            "continuity_bible": {
                                "protagonist_or_subject": "Titanium turbofan blade assembly",
                                "wardrobe_or_materials": "Brushed titanium & thermal orange glow",
                                "palette": "Steel blue and molten amber",
                                "lighting_signature": "Clinical 3-point studio rim light",
                            },
                            "causal_chain": ["hook", "mystery", "escalation", "climax", "twist"],
                        }
                    )
                }
            }
        if step == 1:
            # Attempt 1 returns invalid/short beats -> triggers error-guided JSON retry
            return {"message": {"content": '{"beats": []}'}}
        # Attempt 2 (retry with validation error feedback) succeeds
        assert "VALIDATION ERROR FROM ATTEMPT 1" in payload["messages"][1]["content"]
        return {"message": {"content": json.dumps({"beats": good_beats})}}

    room = CinemaWritersRoom(
        ollama_base_url="http://techradar-ollama-guard-1:11435",
        get_json=fake_get,
        post_json=fake_post,
        blackout_checker=lambda: False,
        use_warm_session=True,
        warm_keep_alive="3m",
    )
    plan = room.compile_script(
        title="How a Turbofan Jet Engine Survives 1,700C",
        studio_style="zack_3d",
        target_format="short_9x16",
    )

    assert plan.genre_pack == "mechanical-engineering"
    assert plan.continuity_bible is not None
    assert "Titanium turbofan" in plan.continuity_bible.protagonist_or_subject
    assert all(
        b.illustration_prompt.startswith(plan.continuity_bible.prompt_prefix()) for b in plan.beats
    )
    assert all("Continuity Bible" not in b.illustration_prompt for b in plan.beats)
    assert all(call["keep_alive"] == "3m" for call in chat_calls)
    assert len(unload_calls) >= 1
    assert unload_calls[-1]["model"] == "qwen3.5:9b"
    assert unload_calls[-1]["keep_alive"] == 0


def test_cinema_writers_room_preserves_original_slm_story_without_boilerplate() -> None:
    slm_beats = [
        {
            "beat_id": f"beat-{i + 1:02d}",
            "act": "hook" if i == 0 else ("twist_loop" if i == 11 else "escalation"),
            "speaker_id": "challenger" if i % 3 == 2 else "narrator",
            "emotion": "suspense",
            "narration": (
                f"In 1983 Serpukhov-15 bunker, alarm number {i + 1} flashed because "
                "orbital sunlight struck high-altitude clouds."
            ),
            "on_screen_caption": f"ALARM {i + 1}",
            "visual_engine": "cinematic_scene",
            "camera_rail": "dolly_push_in",
            "illustration_prompt": (
                f"Moody 1983 Soviet nuclear radar bunker beat {i + 1}, amber CRT glow, no text."
            ),
            "sfx_cue": "tension_tick",
            "music_state": "pulse",
            "target_duration_sec": 2.6,
        }
        for i in range(12)
    ]

    def fake_get(_path: str, _timeout: float) -> dict[str, Any]:
        return {"models": [{"name": "qwen3.5:9b"}, {"name": "gemma4:e4b"}]}

    call_n = {"n": 0}

    def fake_post(_path: str, _payload: dict[str, Any], _timeout: float) -> dict[str, Any]:
        call_n["n"] += 1
        if call_n["n"] == 1:
            return {"message": {"content": json.dumps({"premise": "1983 radar glitch"})}}
        if call_n["n"] == 2:
            return {"message": {"content": json.dumps({"beats": slm_beats})}}
        # Simulate critic/rewrite timing out -> must STILL preserve original SLM story!
        raise TimeoutError("simulated slow critic")

    room = CinemaWritersRoom(
        ollama_base_url="http://127.0.0.1:11435",
        get_json=fake_get,
        post_json=fake_post,
        blackout_checker=lambda: False,
    )
    plan = room.compile_script(
        title="The 1983 Radar Glitch That Almost Triggered World War III",
        studio_style="fern_mystery",
        target_format="short_9x16",
    )
    assert plan.director_model == "qwen3.5:9b"
    assert "Serpukhov-15" in plan.beats[0].narration
    assert any(b.music_state == "silence_drop" for b in plan.beats)
    assert "looks completely stable under normal load" not in plan.beats[1].narration


def test_infer_props_and_fast_9b_timeout_fallback_to_4b() -> None:
    good_beats = [
        {k: v for k, v in b.items() if k != "scene_3d"} for b in _sample_high_craft_beats(12)
    ]
    models_called: list[str] = []

    def fake_get(_path: str, _timeout: float) -> dict[str, Any]:
        return {"models": [{"name": "qwen3.5:9b"}, {"name": "qwen3.5:4b"}, {"name": "gemma4:e4b"}]}

    def fake_post(path: str, payload: dict[str, Any], _timeout: float) -> dict[str, Any]:
        if path == "/api/generate":
            return {"done": True}
        model = str(payload.get("model") or "")
        models_called.append(model)
        if model == "qwen3.5:9b":
            raise TimeoutError("timed out")
        if len(models_called) == 2:
            return {"message": {"content": json.dumps({"premise": "Jet turbine blades"})}}
        return {"message": {"content": json.dumps({"beats": good_beats})}}

    room = CinemaWritersRoom(
        ollama_base_url="http://127.0.0.1:11435",
        get_json=fake_get,
        post_json=fake_post,
        blackout_checker=lambda: False,
        use_warm_session=True,
    )
    plan = room.compile_script(
        title="How a Jet Engine Compresses Air Without Melting Its Own Blades",
        studio_style="zack_3d",
        target_format="short_9x16",
    )
    assert plan.director_model == "qwen3.5:4b"
    # Must NOT retry qwen3.5:9b multiple times after Pass 1 timed out!
    assert models_called.count("qwen3.5:9b") == 1
    assert any(
        b.scene_3d is not None and b.scene_3d.primary_prop == "jet_engine" for b in plan.beats
    )
