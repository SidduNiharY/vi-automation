"""Offline unit tests for U11/U16 5-pass MultiPassScriptPipeline & OllamaSequentialClient."""

from __future__ import annotations

import ast
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from vi_automation.compliance.pacing import AntiSlopViolationError
from vi_automation.db.session import DatabaseManager
from vi_automation.pipeline.orchestrator import StoryPipelineOrchestrator
from vi_automation.pipeline.reader import QuarantinedReader
from vi_automation.pipeline.slm_director import (
    CURATED_REGISTRY_BLOCK_IDS,
    HOOK_ARCHETYPES,
    BeatVisualDirection,
    CrossFamilyModelError,
    FewShotExemplar,
    HookTournamentJudge,
    MultiPassScriptPipeline,
    OllamaSequentialClient,
    ScriptCritiqueReport,
    UnsafeOllamaHostError,
    expand_style_bible_prompt,
)
from vi_automation.pipeline.verifier import CheckerVerdict, FactVerifier
from vi_automation.schemas.intake import IntakeVerdict, SanitizedDocument
from vi_automation.schemas.profile import load_channel_profile
from vi_automation.schemas.story_spec import FactClaim, TargetFormat, VisualGrammar

ROOT = Path(__file__).resolve().parents[2]
SLM_DIRECTOR_PATH = ROOT / "src" / "vi_automation" / "pipeline" / "slm_director.py"
TECH_PROFILE = load_channel_profile(ROOT / "config" / "profiles" / "tech_ai_explainers.yaml")


def _sample_claims() -> list[FactClaim]:
    return [
        FactClaim(
            claim_id="c-1",
            statement=(
                "network_mode: none removes the container network stack at the Linux kernel level."
            ),
            verbatim_quote="network_mode: none removes the container network stack.",
            source_urls=["https://docs.docker.com/engine/network/"],
            registrable_domains=["docker.com"],
            is_official_primary_source=True,
            verified_by="gemma4:e2b-it-qat",
        ),
        FactClaim(
            claim_id="c-2",
            statement=(
                "CaMeL separates control flow from untrusted data flow using a tool-less Reader."
            ),
            verbatim_quote="separating control flow from untrusted data flow",
            source_urls=["https://arxiv.org/abs/2503.18813"],
            registrable_domains=["arxiv.org"],
            is_official_primary_source=True,
            verified_by="gemma4:e2b-it-qat",
        ),
    ]


def _sample_exemplars() -> list[FewShotExemplar]:
    return [
        FewShotExemplar(
            channel_profile_id="tech_ai_explainers",
            episode_id="ep-win-1",
            kind="winner_hook",
            hook_text="One hidden container flag kills 100% of data exfiltration.",
            script_excerpt="Zero sockets. Zero leaks. Here is the exact kernel boundary.",
            retention_score=0.91,
            skip_rate=0.14,
        ),
        FewShotExemplar(
            channel_profile_id="tech_ai_explainers",
            episode_id="ep-bad-1",
            kind="anti_pattern",
            hook_text="In today's fast-paced world, let's delve into container security.",
            script_excerpt="Containers are a game-changer for modern cloud workloads.",
            retention_score=0.22,
            skip_rate=0.68,
        ),
    ]


class _FakeOllamaTransport:
    """Offline mock transport responding deterministically to sequential Pass 1-5 calls."""

    def __init__(
        self,
        *,
        inject_cliche_once: bool = False,
        inject_permanent_cliche: bool = False,
        critique_reject_rounds: int = 1,
    ) -> None:
        self.inject_cliche_once = inject_cliche_once
        self.inject_permanent_cliche = inject_permanent_cliche
        self.critique_reject_rounds = critique_reject_rounds
        self.requests: list[tuple[str, dict[str, Any]]] = []
        self._critique_calls = 0

    async def post_json(self, url: str, payload: dict[str, Any]) -> dict[str, Any]:
        self.requests.append((url, payload))
        if url.endswith("/api/generate"):
            return {"done": True}

        sys_prompt = payload["messages"][0]["content"]
        user_payload = json.loads(payload["messages"][1]["content"])

        if "Pass 1 Outline" in sys_prompt:
            return {
                "message": {
                    "content": json.dumps(
                        {
                            "title": "Why Zero-Network Sandboxes Stop AI Leaks",
                            "narrative_archetype": "system_anatomy",
                            "seamless_loop": False,
                            "beats": [
                                {
                                    "beat_id": "b0",
                                    "arc_role": "tension",
                                    "objective": "Open with kernel isolation hook",
                                    "bound_claim_ids": ["c-1"],
                                    "duration_hint_s": 4.0,
                                    "suggested_speaker_id": "narrator",
                                },
                                {
                                    "beat_id": "b1",
                                    "arc_role": "concrete_anchor",
                                    "objective": "Show network_mode none removing eth0",
                                    "bound_claim_ids": ["c-1"],
                                    "duration_hint_s": 5.0,
                                    "suggested_speaker_id": "analyst",
                                },
                                {
                                    "beat_id": "b2",
                                    "arc_role": "twist",
                                    "objective": "Reveal CaMeL tool-less Reader separation",
                                    "bound_claim_ids": ["c-2"],
                                    "duration_hint_s": 5.0,
                                    "suggested_speaker_id": "narrator",
                                },
                                {
                                    "beat_id": "b3",
                                    "arc_role": "loop_payoff",
                                    "objective": "Crisp engineering takeaway",
                                    "bound_claim_ids": ["c-1", "c-2"],
                                    "duration_hint_s": 4.0,
                                    "suggested_speaker_id": "narrator",
                                },
                            ],
                        }
                    )
                }
            }

        if "Draft exactly 5 distinct" in sys_prompt:
            candidates = [
                {
                    "archetype": arch,
                    "hook_text": f"Hook {idx} ({arch}): zero sockets block leaks cold.",
                    "visual_anchor": f"Close-up server rack LED cut for {arch}",
                }
                for idx, arch in enumerate(HOOK_ARCHETYPES)
            ]
            return {"message": {"content": json.dumps({"candidates": candidates})}}

        if "Score each hook 1-10" in sys_prompt:
            score_map = {
                "curiosity_gap": 7.5,
                "contrarian_stat": 9.4,
                "mid_action_cliffhanger": 8.1,
                "myth_bust": 7.0,
                "visual_contrast": 8.3,
            }
            scores = [
                {
                    "archetype": arch,
                    "specificity": 9 if arch == "contrarian_stat" else 7,
                    "curiosity_gap": 9 if arch == "contrarian_stat" else 7,
                    "zero_cliche": 10,
                    "overall_score": score_map[arch],
                    "rationale": f"Scored {arch}",
                }
                for arch in HOOK_ARCHETYPES
            ]
            return {"message": {"content": json.dumps({"scores": scores})}}

        if "Pass 3 Spoken-Word Copywriter" in sys_prompt:
            if self.inject_cliche_once or self.inject_permanent_cliche:
                b0_text = (
                    "In today's fast-paced world, this game-changer will delve into sandboxes."
                )
            else:
                b0_text = (
                    "Zero sockets. One Linux kernel flag stops rogue AI agents "
                    "from leaking secrets."
                )
            return {
                "message": {
                    "content": json.dumps(
                        {
                            "beats": [
                                {
                                    "beat_id": "b0",
                                    "narration_text": b0_text,
                                    "duration_hint_s": 4.5,
                                    "speaker_id": "narrator",
                                    "emphasis_words": ["Zero", "sockets"],
                                },
                                {
                                    "beat_id": "b1",
                                    "narration_text": (
                                        "Wait. When Docker sets network mode none, "
                                        "the container loses its virtual ethernet "
                                        "interface instantly."
                                    ),
                                    "duration_hint_s": 5.5,
                                    "speaker_id": "analyst",
                                    "emphasis_words": ["network", "none"],
                                },
                                {
                                    "beat_id": "b2",
                                    "narration_text": (
                                        "Then CaMeL locks the Reader. Zero tools. "
                                        "Untrusted text can never trigger a publish "
                                        "socket or shell command."
                                    ),
                                    "duration_hint_s": 6.0,
                                    "speaker_id": "narrator",
                                    "emphasis_words": ["CaMeL", "Zero"],
                                },
                                {
                                    "beat_id": "b3",
                                    "narration_text": (
                                        "No route out. Architecture beats prompt luck "
                                        "every single time."
                                    ),
                                    "duration_hint_s": 4.0,
                                    "speaker_id": "narrator",
                                    "emphasis_words": ["Architecture"],
                                },
                            ]
                        }
                    )
                }
            }

        if "Anti-Slop Repair" in sys_prompt:
            if self.inject_permanent_cliche:
                repaired_b0 = "Let's delve into this game-changer right now!"
            else:
                repaired_b0 = (
                    "Zero sockets. One Linux kernel flag stops rogue AI agents "
                    "from leaking secrets."
                )
            repaired = list(user_payload["beats"])
            repaired[0]["narration_text"] = repaired_b0
            return {"message": {"content": json.dumps({"beats": repaired})}}

        if "Pass 4 Cross-Family Critic" in sys_prompt:
            self._critique_calls += 1
            if self._critique_calls <= self.critique_reject_rounds:
                return {
                    "message": {
                        "content": json.dumps(
                            {
                                "approved": False,
                                "overall_score": 6.8,
                                "flags": [
                                    {
                                        "beat_id": "b2",
                                        "issue_type": "missing_concrete_number",
                                        "detail": "Add explicit zero-tool isolation count.",
                                        "suggested_fix": (
                                            "Mention 0 tools and 5 import-linter contracts."
                                        ),
                                    }
                                ],
                            }
                        )
                    }
                }
            return {
                "message": {
                    "content": json.dumps({"approved": True, "overall_score": 9.1, "flags": []})
                }
            }

        if "Pass 4 Rewriter" in sys_prompt:
            patched = []
            for beat in user_payload["current_beats"]:
                patched.append(
                    {
                        **beat,
                        "narration_text": (
                            "Then CaMeL strips all tools to zero. Five import contracts lock "
                            "the Reader away from every publish socket."
                        ),
                    }
                )
            return {"message": {"content": json.dumps({"patched_beats": patched})}}

        if "Pass 5 Constrained Visual Director" in sys_prompt:
            grammars = [
                VisualGrammar.PARALLAX_25D.value,
                VisualGrammar.ARCHIFY_CHOREOGRAPHY.value,
                VisualGrammar.HYPERFRAMES_KINETIC.value,
                VisualGrammar.PROCEDURAL_3D.value,
            ]
            blocks = [
                "frame-macos-notification",
                "bar-chart-race",
                "caption-editorial-emphasis",
                "cinematic-zoom",
            ]
            cues = ["urgent_hook", "skeptical_question", "curious_reveal", "crisp_takeaway"]
            sfx = ["riser", "ui_click", "low_hit", "whoosh"]
            rates = [1.08, 1.02, 0.96, 1.04]
            directions = []
            for idx, b in enumerate(user_payload["beats"]):
                directions.append(
                    {
                        "beat_id": b["beat_id"],
                        "visual_grammar": grammars[idx % len(grammars)],
                        "registry_block_id": blocks[idx % len(blocks)],
                        "camera_motion": "punch_in" if idx == 0 else "slow_drift",
                        "speaker_id": b["speaker_id"],
                        "delivery_cue": cues[idx % len(cues)],
                        "speech_rate": rates[idx % len(rates)],
                        "raw_image_prompt": (
                            f"Security engineer inspecting server rack for {b['beat_id']}"
                        ),
                        "sfx_cue_type": sfx[idx % len(sfx)],
                        "visual_layers": [
                            "layer1_bg_server_room",
                            f"layer2_ui:{blocks[idx % len(blocks)]}",
                            "layer3_fg_engineer_cutout",
                        ],
                    }
                )
            return {"message": {"content": json.dumps({"directions": directions})}}

        raise AssertionError(f"Unexpected prompt: {sys_prompt}")


def test_slm_director_preserves_vsec16_isolation_ast() -> None:
    tree = ast.parse(SLM_DIRECTOR_PATH.read_text(encoding="utf-8"))
    forbidden_prefixes = (
        "httpx",
        "requests",
        "subprocess",
        "vi_automation.pipeline.reader",
        "vi_automation.intake",
        "vi_automation.sourcing",
        "vi_automation.publisher",
        "vi_automation.bot",
        "vi_automation.media",
    )
    imported: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.append(node.module)
    for mod in imported:
        for bad in forbidden_prefixes:
            assert not (mod == bad or mod.startswith(f"{bad}.")), (
                f"VSEC-16 violation: slm_director.py imported forbidden module {mod!r}"
            )


def test_cross_family_and_schema_guards() -> None:
    # Non-loopback Ollama URL is rejected
    with pytest.raises(UnsafeOllamaHostError):
        OllamaSequentialClient("https://evil.example.com:11434")

    transport = _FakeOllamaTransport()
    client = OllamaSequentialClient("http://127.0.0.1:11435", transport=transport)

    # Same-family judge or critic is rejected
    with pytest.raises(CrossFamilyModelError):
        HookTournamentJudge(client=client, drafter_model="qwen3.5:4b", judge_model="qwen3.5:9b")
    with pytest.raises(CrossFamilyModelError):
        MultiPassScriptPipeline(
            client=client, drafter_model="gemma4:e2b-it-qat", critic_model="gemma4:12b-it-qat"
        )

    # Max critique rounds strictly bounded <= 2
    with pytest.raises(ValueError, match="max_critique_rounds"):
        MultiPassScriptPipeline(client=client, max_critique_rounds=3)

    # ScriptCritiqueReport enforces extra="forbid" and approved/flags consistency
    with pytest.raises(ValidationError):
        ScriptCritiqueReport(approved=True, overall_score=9.0, extra_field="bad")  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        ScriptCritiqueReport.model_validate(
            {
                "approved": True,
                "overall_score": 8.0,
                "flags": [
                    {
                        "beat_id": "b0",
                        "issue_type": "weak_hook",
                        "detail": "flat",
                        "suggested_fix": "add stat",
                    }
                ],
            }
        )

    # BeatVisualDirection rejects arbitrary non-allowlisted registry blocks
    with pytest.raises(ValidationError, match="CURATED_REGISTRY_BLOCK_IDS"):
        BeatVisualDirection(
            beat_id="b0",
            visual_grammar=VisualGrammar.HYPERFRAMES_KINETIC,
            registry_block_id="custom-raw-css-box",
            raw_image_prompt="server room",
        )

    styled = expand_style_bible_prompt("Engineer holding SSD", TECH_PROFILE)
    assert "cobalt-studio" in styled
    assert "#060b16" in styled


async def test_five_pass_pipeline_full_run_with_keep_alive_swaps_and_repair() -> None:
    transport = _FakeOllamaTransport(inject_cliche_once=True, critique_reject_rounds=1)
    client = OllamaSequentialClient("http://127.0.0.1:11435", transport=transport)
    pipeline = MultiPassScriptPipeline(client=client, max_critique_rounds=2)

    result = await pipeline.generate_story_spec(
        episode_id="ep-slm-v2-01",
        topic="How network_mode none and CaMeL stop AI agent leaks",
        profile=TECH_PROFILE,
        verified_claims=_sample_claims(),
        exemplars=_sample_exemplars(),
        target_formats=[TargetFormat.YOUTUBE_SHORT, TargetFormat.INSTAGRAM_REEL],
    )

    # Pass 2 tournament selected highest-scoring archetype ("contrarian_stat": 9.4)
    assert result.hook_tournament.winner.archetype == "contrarian_stat"
    assert result.hook_tournament.winner_score == pytest.approx(9.4)
    assert len(result.hook_tournament.candidates) == 5

    # Pass 4 ran 2 rounds (round 1 patched b2, round 2 approved)
    assert len(result.critique_rounds) == 2
    assert result.critique_rounds[0].approved is False
    assert result.critique_rounds[1].approved is True
    assert "Five import contracts" in result.story_spec.beats[2].narration_text

    # Pass 5 populated all 7 U11-U17 StoryBeat fields cleanly
    spec = result.story_spec
    assert spec.hook_archetype == "contrarian_stat"
    assert len(spec.distinct_visual_grammars) >= 3
    for beat in spec.beats:
        assert beat.registry_block_id in CURATED_REGISTRY_BLOCK_IDS
        assert beat.camera_motion is not None
        assert beat.delivery_cue is not None
        assert 0.80 <= beat.speech_rate <= 1.25
        assert beat.image_prompt_styled is not None and "cobalt-studio" in beat.image_prompt_styled
        assert beat.sfx_cue_type is not None
        assert len(beat.visual_layers) == 3

    # Multi-speaker assignment preserved ("narrator" + "analyst")
    assert {b.speaker_id for b in spec.beats} == {"narrator", "analyst"}

    # OllamaSequentialClient sent keep_alive=0 on every chat call AND flushed models on swaps!
    chat_calls = [p for url, p in transport.requests if url.endswith("/api/chat")]
    gen_unloads = [p for url, p in transport.requests if url.endswith("/api/generate")]
    assert all(p["keep_alive"] == 0 for p in chat_calls)
    assert len(gen_unloads) >= 3  # qwen -> gemma -> qwen -> gemma -> qwen -> final unload
    assert all(p["keep_alive"] == 0 for p in gen_unloads)
    assert client.active_model is None

    # Verify Pass 1 & Judge/Critic used think=True while Copywriter/Director used think=False
    pass1_call = chat_calls[0]
    assert pass1_call["model"] == "qwen3.5:4b" and pass1_call["think"] is True
    judge_call = next(p for p in chat_calls if p["model"] == "gemma4:e2b-it-qat")
    assert judge_call["think"] is True


async def test_five_pass_pipeline_blocks_unrepaired_cliche_and_caps_critique_at_2_rounds() -> None:
    # Unrepaired cliché fails deterministically with AntiSlopViolationError
    bad_transport = _FakeOllamaTransport(inject_permanent_cliche=True)
    bad_client = OllamaSequentialClient("http://127.0.0.1:11434", transport=bad_transport)
    bad_pipeline = MultiPassScriptPipeline(client=bad_client)
    with pytest.raises(AntiSlopViolationError, match="cliché"):
        await bad_pipeline.generate_story_spec(
            episode_id="ep-slop-1",
            topic="Sandboxes",
            profile=TECH_PROFILE,
            verified_claims=_sample_claims(),
            target_formats=[TargetFormat.YOUTUBE_SHORT],
        )

    # Even if critic rejects 10 times, Pass 4 stops strictly at max_critique_rounds=2
    strict_transport = _FakeOllamaTransport(critique_reject_rounds=10)
    strict_client = OllamaSequentialClient("http://127.0.0.1:11434", transport=strict_transport)
    strict_pipeline = MultiPassScriptPipeline(client=strict_client, max_critique_rounds=2)
    res = await strict_pipeline.generate_story_spec(
        episode_id="ep-cap-1",
        topic="Sandboxes",
        profile=TECH_PROFILE,
        verified_claims=_sample_claims(),
        target_formats=[TargetFormat.YOUTUBE_SHORT],
    )
    assert len(res.critique_rounds) == 2

    # Flagged untrusted claim is hard-rejected before Pass 1
    untrusted_claim = _sample_claims()[0].model_copy(update={"flagged_untrusted": True})
    with pytest.raises(ValueError, match="flagged_untrusted"):
        await strict_pipeline.generate_story_spec(
            episode_id="ep-untrusted",
            topic="Bad",
            profile=TECH_PROFILE,
            verified_claims=[untrusted_claim],
            target_formats=[TargetFormat.YOUTUBE_SHORT],
        )


class _FakeReaderCompleter:
    model_name = "qwen3.5:4b"
    model_family = "qwen"

    async def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        tools: None = None,
    ) -> dict[str, Any]:
        return {
            "seed_id": "seed-camel",
            "title": "Zero-Network Sandbox Defense",
            "summary": "Explains kernel isolation and CaMeL.",
            "claims": [
                {
                    "claim_id": "c-1",
                    "statement": "network_mode: none removes the container network stack.",
                    "verbatim_quote": "network_mode: none removes the container network stack.",
                    "is_official_primary_source": True,
                }
            ],
        }


class _FakeChecker:
    model_name = "gemma4:e2b-it-qat"
    model_family = "gemma"

    async def verify_claim(self, claim: FactClaim, clean_doc: SanitizedDocument) -> CheckerVerdict:
        return CheckerVerdict(supported=True, quote=claim.verbatim_quote)


async def test_orchestrator_integrates_multi_pass_director_and_exemplars() -> None:
    db = DatabaseManager("sqlite:///:memory:")
    db.create_all()

    transport = _FakeOllamaTransport(critique_reject_rounds=0)
    ollama_client = OllamaSequentialClient("http://127.0.0.1:11435", transport=transport)
    director = MultiPassScriptPipeline(client=ollama_client)

    clean_doc = SanitizedDocument(
        doc_id="doc-docker-1",
        source_url="https://docs.docker.com/engine/network/",
        registrable_domain="docker.com",
        mime_type="text/plain",
        sha256="a" * 64,
        byte_size=128,
        verdict=IntakeVerdict.CLEAN,
        clean_text="In Linux, network_mode: none removes the container network stack.",
        ingested_at=datetime.now(UTC),
    )

    with db.session() as session:
        orch = StoryPipelineOrchestrator(
            session=session,
            reader=QuarantinedReader(_FakeReaderCompleter()),
            verifier=FactVerifier(checker=_FakeChecker(), reader_model_family="qwen"),
            multi_pass_director=director,
        )
        run = await orch.run_autonomous(
            episode_id="ep-orch-slm-1",
            topic="Docker zero-network sandboxes for AI agents",
            profile=TECH_PROFILE,
            source_docs=[clean_doc],
            few_shot_exemplars=_sample_exemplars(),
        )
        assert run.blocked_reason is None
        assert run.story_spec is not None
        assert run.story_spec.hook_archetype == "contrarian_stat"
        assert run.story_spec.beats[0].registry_block_id in CURATED_REGISTRY_BLOCK_IDS

    db.dispose()
