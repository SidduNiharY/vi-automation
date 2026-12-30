"""U11 & U16: 5-Pass Local SLM Writing Engine, Hook Tournament & Sequential Ollama Client.

SECURITY INVARIANTS (VSEC-16, VSEC-40):
- NEVER imports `vi_automation.pipeline.reader`, `vi_automation.intake`, `vi_automation.sourcing`,
  `vi_automation.publisher`, `vi_automation.bot`, or `vi_automation.media`.
- Consumes ONLY verified `FactClaim[]` (refusing any `flagged_untrusted=True` claim) and
  curated `FewShotExemplar[]` — untrusted raw documents never enter creative passes.
- `OllamaSequentialClient` connects strictly to local loopback Ollama (`127.0.0.1` / `localhost`)
  and sends `keep_alive: 0` on every model swap to stay strictly under TUF's 6 GB VRAM ceiling.
"""

from __future__ import annotations

import asyncio
import http.client
import json
from collections.abc import Sequence
from typing import Any, Literal, Protocol, runtime_checkable
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from vi_automation.compliance.pacing import (
    AntiSlopViolationError,
    check_anti_slop_and_cadence,
)
from vi_automation.schemas.profile import ChannelProfile
from vi_automation.schemas.story_spec import (
    AssetProvenance,
    FactClaim,
    StoryBeat,
    StoryProvenance,
    StorySpec,
    TargetFormat,
    VisualGrammar,
)

HOOK_ARCHETYPES: tuple[str, ...] = (
    "curiosity_gap",
    "contrarian_stat",
    "mid_action_cliffhanger",
    "myth_bust",
    "visual_contrast",
)

CURATED_REGISTRY_BLOCK_IDS: frozenset[str] = frozenset(
    {
        "caption-clip-wipe",
        "caption-editorial-emphasis",
        "bar-chart-race",
        "frame-data-chart-nyt",
        "frame-macos-notification",
        "frame-glitch-title",
        "frame-light-leak-cinema",
        "social-x-post-card",
        "social-reddit-card",
        "social-spotify-card",
        "vfx-text-cursor",
        "chromatic-radial-split",
        "beat-freeze-cut",
        "cinematic-zoom",
        "camera-shake",
    }
)

VALID_DELIVERY_CUES: frozenset[str] = frozenset(
    {
        "urgent_hook",
        "curious_reveal",
        "quiet_tension",
        "skeptical_question",
        "crisp_takeaway",
    }
)

VALID_SFX_CUE_TYPES: frozenset[str] = frozenset({"riser", "whoosh", "ui_click", "low_hit"})

VALID_CRITIQUE_ISSUES: frozenset[str] = frozenset(
    {
        "weak_hook",
        "flat_pacing",
        "unrenderable_abstract_line",
        "missing_concrete_number",
    }
)

CHANNEL_STYLE_BIBLES: dict[str, str] = {
    "cobalt-studio": (
        "Crisp editorial studio cinematography, 35mm anamorphic lens, cool cobalt rim lighting, "
        "deep midnight navy background (#060b16), cyan (#22d3ee) and emerald (#34d399) accents, "
        "shallow depth of field, high micro-contrast, real physical hardware/human subject."
    ),
    "warm-archival": (
        "16mm documentary film aesthetic, Kodak 500T tungsten palette, warm amber key light, "
        "archival museum realism, textured shadows (#120e0a), muted brass highlights (#f59e0b), "
        "authentic historical objects and human expressions."
    ),
    "amber-cinema": (
        "Anamorphic sci-fi micro-cinema, 40mm vintage prime, volumetric tungsten orange (#fb923c) "
        "against deep slate teal (#05080f), atmospheric haze, tangible spacecraft/lab surfaces, "
        "dramatic rim light."
    ),
    "neutral-studio": (
        "Clean Rec.709 broadcast editorial photography, balanced softbox key light, crisp human "
        "or physical object focal subject, deep neutral backdrop (#090d16), zero text artifacts."
    ),
}

_LOOPBACK_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1"})


class CrossFamilyModelError(ValueError):
    """Raised when Pass 2 Judge or Pass 4 Critic shares the same model family as the Drafter."""


class UnsafeOllamaHostError(ValueError):
    """Raised if OllamaSequentialClient is pointed at a non-loopback remote host."""


class FewShotExemplar(BaseModel):
    """U16 winning hook/beat or anti-pattern exemplar injected into Pass 2 & Pass 3 prompts."""

    model_config = ConfigDict(extra="forbid")

    channel_profile_id: str = Field(min_length=1)
    episode_id: str = Field(min_length=1)
    kind: Literal["winner_hook", "winner_beat", "anti_pattern"]
    hook_text: str = ""
    script_excerpt: str = ""
    retention_score: float = Field(default=0.0, ge=0.0, le=1.0)
    skip_rate: float | None = Field(default=None, ge=0.0, le=1.0)


class OutlineBeat(BaseModel):
    """Pass 1 output beat binding narrative arc role to verified FactClaim IDs."""

    model_config = ConfigDict(extra="forbid")

    beat_id: str = Field(min_length=1)
    arc_role: Literal["tension", "concrete_anchor", "escalation", "twist", "loop_payoff"]
    objective: str = Field(min_length=1)
    bound_claim_ids: list[str] = Field(default_factory=list)
    duration_hint_s: float = Field(default=5.0, gt=0.0, le=25.0)
    suggested_speaker_id: str = Field(default="narrator", min_length=1)


class StoryBeatOutline(BaseModel):
    """Pass 1 structured fact-anchored story beat outline."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1)
    narrative_archetype: str = Field(min_length=1)
    seamless_loop: bool = False
    beats: list[OutlineBeat] = Field(min_length=3)


class HookCandidate(BaseModel):
    """Single Frame-0 hook candidate generated in Pass 2."""

    model_config = ConfigDict(extra="forbid")

    archetype: str = Field(min_length=1)
    hook_text: str = Field(min_length=1)
    visual_anchor: str = Field(default="", max_length=300)


class HookScore(BaseModel):
    """Cross-family Judge evaluation for one hook candidate (1-10)."""

    model_config = ConfigDict(extra="forbid")

    archetype: str = Field(min_length=1)
    specificity: int = Field(ge=1, le=10)
    curiosity_gap: int = Field(ge=1, le=10)
    zero_cliche: int = Field(ge=1, le=10)
    overall_score: float = Field(ge=1.0, le=10.0)
    rationale: str = Field(default="")


class HookTournamentResult(BaseModel):
    """Pass 2 Best-of-5 Cross-Family Hook Tournament result."""

    model_config = ConfigDict(extra="forbid")

    candidates: list[HookCandidate] = Field(min_length=5, max_length=5)
    scores: list[HookScore] = Field(min_length=5, max_length=5)
    winner: HookCandidate
    winner_score: float = Field(ge=1.0, le=10.0)
    judge_model: str = Field(min_length=1)


class DraftedBeatText(BaseModel):
    """Pass 3 spoken-word copywriter output for one beat."""

    model_config = ConfigDict(extra="forbid")

    beat_id: str = Field(min_length=1)
    narration_text: str = Field(min_length=1)
    duration_hint_s: float = Field(gt=0.0, le=25.0)
    speaker_id: str = Field(default="narrator", min_length=1)
    emphasis_words: list[str] = Field(default_factory=list)


class CritiqueFlag(BaseModel):
    """Single beat-level critique defect emitted by the Pass 4 Cross-Family Critic."""

    model_config = ConfigDict(extra="forbid")

    beat_id: str = Field(min_length=1)
    issue_type: Literal[
        "weak_hook",
        "flat_pacing",
        "unrenderable_abstract_line",
        "missing_concrete_number",
    ]
    detail: str = Field(min_length=1)
    suggested_fix: str = Field(min_length=1)


class ScriptCritiqueReport(BaseModel):
    """Strict Pydantic report emitted by Pass 4 Cross-Family Critic (extra='forbid')."""

    model_config = ConfigDict(extra="forbid")

    approved: bool
    overall_score: float = Field(ge=1.0, le=10.0)
    flags: list[CritiqueFlag] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_approval_consistency(self) -> ScriptCritiqueReport:
        if self.approved and self.flags:
            raise ValueError(
                "ScriptCritiqueReport cannot be approved=True while flags is non-empty"
            )
        return self


class BeatVisualDirection(BaseModel):
    """Pass 5 registry-constrained visual + multi-speaker audio direction for one beat."""

    model_config = ConfigDict(extra="forbid")

    beat_id: str = Field(min_length=1)
    visual_grammar: VisualGrammar
    registry_block_id: str = Field(min_length=1)
    camera_motion: str = Field(default="slow_push_in", min_length=1)
    speaker_id: str = Field(default="narrator", min_length=1)
    delivery_cue: str = Field(default="curious_reveal", min_length=1)
    speech_rate: float = Field(default=1.0, ge=0.80, le=1.25)
    raw_image_prompt: str = Field(min_length=1)
    sfx_cue_type: str = Field(default="whoosh", min_length=1)
    visual_layers: list[str] = Field(default_factory=list)

    @field_validator("registry_block_id")
    @classmethod
    def _validate_registry_block(cls, value: str) -> str:
        norm = value.strip()
        if norm not in CURATED_REGISTRY_BLOCK_IDS:
            raise ValueError(
                f"Registry block {value!r} not in CURATED_REGISTRY_BLOCK_IDS allowlist"
            )
        return norm

    @field_validator("delivery_cue")
    @classmethod
    def _validate_delivery_cue(cls, value: str) -> str:
        norm = value.strip()
        if norm not in VALID_DELIVERY_CUES:
            raise ValueError(f"Unsupported delivery_cue {value!r}")
        return norm

    @field_validator("sfx_cue_type")
    @classmethod
    def _validate_sfx_cue(cls, value: str) -> str:
        norm = value.strip()
        if norm not in VALID_SFX_CUE_TYPES:
            raise ValueError(f"Unsupported sfx_cue_type {value!r}")
        return norm


class MultiPassPipelineResult(BaseModel):
    """Complete auditable trace of all 5 passes + final validated StorySpec."""

    model_config = ConfigDict(extra="forbid")

    outline: StoryBeatOutline
    hook_tournament: HookTournamentResult
    critique_rounds: list[ScriptCritiqueReport] = Field(default_factory=list)
    cadence_notes: list[str] = Field(default_factory=list)
    story_spec: StorySpec


@runtime_checkable
class OllamaTransport(Protocol):
    """Injectable async JSON POST transport for local Ollama calls (zero network in tests)."""

    async def post_json(self, url: str, payload: dict[str, Any]) -> dict[str, Any]: ...


class _LoopbackHTTPTransport:
    """Strictly loopback-only JSON POST transport using stdlib http.client in a worker thread."""

    def __init__(self, timeout_s: float = 120.0) -> None:
        self.timeout_s = timeout_s

    def _post_sync(self, url: str, payload: dict[str, Any]) -> dict[str, Any]:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        if host not in _LOOPBACK_HOSTS:
            raise UnsafeOllamaHostError(
                f"OllamaSequentialClient refuses non-loopback host {host!r} ({url!r})"
            )
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"
        body = json.dumps(payload).encode("utf-8")
        conn = http.client.HTTPConnection(host, port, timeout=self.timeout_s)
        try:
            conn.request("POST", path, body=body, headers={"Content-Type": "application/json"})
            resp = conn.getresponse()
            raw = resp.read().decode("utf-8", errors="replace")
            if resp.status >= 400:
                raise RuntimeError(f"Ollama HTTP {resp.status} at {path}: {raw[:300]}")
            return dict(json.loads(raw)) if raw.strip() else {}
        finally:
            conn.close()

    async def post_json(self, url: str, payload: dict[str, Any]) -> dict[str, Any]:
        return await asyncio.to_thread(self._post_sync, url, payload)


@runtime_checkable
class SLMChatClient(Protocol):
    """Protocol for sequential local SLM JSON chat completions (supports `think` & `keep_alive`)."""

    async def chat_json(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        think: bool = False,
        temperature: float = 0.2,
    ) -> dict[str, Any]: ...

    async def unload_model(self, model: str) -> None: ...


class OllamaSequentialClient:
    """Sequential single-tenant Ollama client sending `keep_alive: 0` between model swaps (U16)."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434",
        *,
        transport: OllamaTransport | None = None,
    ) -> None:
        parsed = urlparse(base_url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme != "http" or host not in _LOOPBACK_HOSTS:
            raise UnsafeOllamaHostError(
                f"OllamaSequentialClient requires local loopback HTTP URL, got {base_url!r}"
            )
        self.base_url = base_url.rstrip("/")
        self._transport: OllamaTransport = transport or _LoopbackHTTPTransport()
        self.active_model: str | None = None
        self.unload_events: list[str] = []

    async def unload_model(self, model: str) -> None:
        """Immediately evict `model` from VRAM via Ollama `keep_alive: 0`."""
        await self._transport.post_json(
            f"{self.base_url}/api/generate",
            {"model": model, "prompt": "", "keep_alive": 0, "stream": False},
        )
        self.unload_events.append(model)
        if self.active_model == model:
            self.active_model = None

    async def chat_json(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        think: bool = False,
        temperature: float = 0.2,
    ) -> dict[str, Any]:
        """Run a JSON chat completion, flushing previous model with `keep_alive: 0` on swap."""
        if self.active_model is not None and self.active_model != model:
            await self.unload_model(self.active_model)

        payload: dict[str, Any] = {
            "model": model,
            "stream": False,
            "format": "json",
            "think": think,
            "keep_alive": 0,
            "options": {"temperature": temperature},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        response = await self._transport.post_json(f"{self.base_url}/api/chat", payload)
        # Model is requested with keep_alive=0; record active tracking for explicit swaps too.
        self.active_model = model
        content = response.get("message", {}).get("content", "")
        if isinstance(content, dict):
            return dict(content)
        if isinstance(content, str) and content.strip():
            return dict(json.loads(content))
        if isinstance(response.get("response"), str) and response["response"].strip():
            return dict(json.loads(response["response"]))
        raise ValueError(f"Ollama returned empty JSON content for model {model!r}")


def expand_style_bible_prompt(raw_prompt: str, profile: ChannelProfile) -> str:
    """Inject the profile's locked Lighting/Lens/Palette Style Bible into an image prompt."""
    bible = CHANNEL_STYLE_BIBLES.get(
        profile.color_lut_preset, CHANNEL_STYLE_BIBLES["neutral-studio"]
    )
    clean_raw = " ".join(raw_prompt.strip().split())
    return f"{clean_raw}. Visual style DNA ({profile.color_lut_preset}): {bible}"


def _model_family(model_name: str) -> str:
    base = model_name.strip().lower().split(":", 1)[0]
    for prefix in ("qwen", "gemma", "llama", "mistral", "phi", "deepseek"):
        if base.startswith(prefix):
            return prefix
    return base


class HookTournamentJudge:
    """Pass 2 Best-of-5 Cross-Family Hook Tournament (drafter vs distinct-family judge)."""

    def __init__(
        self,
        *,
        client: SLMChatClient,
        drafter_model: str = "qwen3.5:4b",
        judge_model: str = "gemma4:e2b-it-qat",
    ) -> None:
        if _model_family(drafter_model) == _model_family(judge_model):
            raise CrossFamilyModelError(
                f"HookTournamentJudge requires cross-family models: drafter={drafter_model!r} "
                f"and judge={judge_model!r} share family {_model_family(drafter_model)!r}"
            )
        self.client = client
        self.drafter_model = drafter_model
        self.judge_model = judge_model

    async def run_tournament(
        self,
        *,
        topic: str,
        outline: StoryBeatOutline,
        profile: ChannelProfile,
        exemplars: Sequence[FewShotExemplar] = (),
    ) -> HookTournamentResult:
        """Draft 5 distinct Frame-0 hooks across archetypes and select highest-scoring winner."""
        winners = [e.hook_text for e in exemplars if e.kind == "winner_hook" and e.hook_text][:3]
        anti = [e.hook_text for e in exemplars if e.kind == "anti_pattern" and e.hook_text][:3]

        draft_prompt = json.dumps(
            {
                "task": "generate_five_hooks",
                "topic": topic,
                "profile_id": profile.profile_id,
                "archetypes": list(HOOK_ARCHETYPES),
                "outline_title": outline.title,
                "winning_hook_exemplars": winners,
                "avoid_anti_patterns": anti,
            }
        )
        draft_raw = await self.client.chat_json(
            model=self.drafter_model,
            system_prompt=(
                "Draft exactly 5 distinct 0-2s opening hooks, one per archetype. "
                'Return JSON: {"candidates": [{"archetype", "hook_text", "visual_anchor"}]}.'
            ),
            user_prompt=draft_prompt,
            think=False,
            temperature=0.5,
        )
        candidates = [HookCandidate.model_validate(c) for c in draft_raw.get("candidates", [])]
        if len(candidates) != 5:
            raise ValueError(f"Pass 2 expected exactly 5 hook candidates, got {len(candidates)}")

        # Cross-family judge scores each candidate 1-10 with think=True.
        judge_prompt = json.dumps(
            {
                "task": "score_five_hooks",
                "topic": topic,
                "candidates": [c.model_dump(mode="json") for c in candidates],
                "avoid_anti_patterns": anti,
            }
        )
        judge_raw = await self.client.chat_json(
            model=self.judge_model,
            system_prompt=(
                "Score each hook 1-10 on specificity, curiosity_gap, zero_cliche, "
                'and overall_score. Return JSON: {"scores": [{"archetype", "specificity", '
                '"curiosity_gap", "zero_cliche", "overall_score", "rationale"}]}.'
            ),
            user_prompt=judge_prompt,
            think=True,
            temperature=0.1,
        )
        scores = [HookScore.model_validate(s) for s in judge_raw.get("scores", [])]
        if len(scores) != 5:
            raise ValueError(f"Pass 2 Judge expected 5 hook scores, got {len(scores)}")

        score_by_arch = {s.archetype: s for s in scores}
        best_candidate = candidates[0]
        best_score = -1.0
        for cand in candidates:
            sc = score_by_arch.get(cand.archetype)
            val = sc.overall_score if sc is not None else 0.0
            if val > best_score:
                best_score = val
                best_candidate = cand

        return HookTournamentResult(
            candidates=candidates,
            scores=scores,
            winner=best_candidate,
            winner_score=best_score,
            judge_model=self.judge_model,
        )


def _format_exemplar_context(exemplars: Sequence[FewShotExemplar]) -> dict[str, list[str]]:
    return {
        "winner_hooks": [e.hook_text for e in exemplars if e.kind == "winner_hook" and e.hook_text][
            :3
        ],
        "winner_beats": [
            e.script_excerpt for e in exemplars if e.kind == "winner_beat" and e.script_excerpt
        ][:3],
        "anti_patterns": [
            e.hook_text or e.script_excerpt for e in exemplars if e.kind == "anti_pattern"
        ][:3],
    }


class MultiPassScriptPipeline:
    """U11 5-pass local SLM writing & constrained visual direction pipeline."""

    def __init__(
        self,
        *,
        client: SLMChatClient,
        drafter_model: str = "qwen3.5:4b",
        critic_model: str = "gemma4:e2b-it-qat",
        max_critique_rounds: int = 2,
        target_wpm_range: tuple[float, float] = (130.0, 175.0),
    ) -> None:
        if _model_family(drafter_model) == _model_family(critic_model):
            raise CrossFamilyModelError(
                f"MultiPassScriptPipeline requires cross-family drafter ({drafter_model!r}) "
                f"and critic ({critic_model!r})"
            )
        if max_critique_rounds < 0 or max_critique_rounds > 2:
            raise ValueError("Pass 4 max_critique_rounds must be bounded in [0, 2]")

        self.client = client
        self.drafter_model = drafter_model
        self.critic_model = critic_model
        self.max_critique_rounds = max_critique_rounds
        self.target_wpm_range = target_wpm_range
        self.hook_judge = HookTournamentJudge(
            client=client,
            drafter_model=drafter_model,
            judge_model=critic_model,
        )

    async def generate_story_spec(
        self,
        *,
        episode_id: str,
        topic: str,
        profile: ChannelProfile,
        verified_claims: Sequence[FactClaim],
        exemplars: Sequence[FewShotExemplar] = (),
        target_formats: list[TargetFormat] | None = None,
        media_assets: Sequence[AssetProvenance] = (),
    ) -> MultiPassPipelineResult:
        """Execute all 5 narrow sequential passes over verified claims -> canonical StorySpec."""
        for claim in verified_claims:
            if claim.flagged_untrusted:
                raise ValueError(
                    f"VSEC-16/36 violation: flagged_untrusted claim {claim.claim_id!r} "
                    "cannot enter MultiPassScriptPipeline"
                )

        exemplar_ctx = _format_exemplar_context(exemplars)
        formats = target_formats or list(profile.default_formats)
        speaker_roles = sorted(profile.voice_blend.speaker_map.keys()) or ["narrator"]

        # ------------------------------------------------------------------
        # Pass 1: Fact-Anchored Story Beat Outline (think=True)
        # ------------------------------------------------------------------
        outline_raw = await self.client.chat_json(
            model=self.drafter_model,
            system_prompt=(
                "Pass 1 Outline: Convert verified FactClaims into a tight narrative arc "
                "(tension -> concrete_anchor -> escalation -> twist -> loop_payoff). "
                "Bind each beat to verified claim_ids. Return strict JSON."
            ),
            user_prompt=json.dumps(
                {
                    "topic": topic,
                    "profile_id": profile.profile_id,
                    "speaker_roles": speaker_roles,
                    "verified_claims": [c.model_dump(mode="json") for c in verified_claims],
                }
            ),
            think=True,
            temperature=0.2,
        )
        outline = StoryBeatOutline.model_validate(outline_raw)

        # ------------------------------------------------------------------
        # Pass 2: Best-of-5 Cross-Family Hook Tournament
        # ------------------------------------------------------------------
        tournament = await self.hook_judge.run_tournament(
            topic=topic,
            outline=outline,
            profile=profile,
            exemplars=exemplars,
        )

        # ------------------------------------------------------------------
        # Pass 3: Few-Shot Spoken-Word Copywriter + Anti-Slop Cadence Gate
        # ------------------------------------------------------------------
        copy_raw = await self.client.chat_json(
            model=self.drafter_model,
            system_prompt=(
                "Pass 3 Spoken-Word Copywriter: Expand outline beats into crisp spoken narration "
                "(145-165 WPM). Beat 0 MUST use the winning hook verbatim. Alternate 4-6 word "
                "punches with 12-15 word tension builders. Zero AI clichés. Return JSON "
                '{"beats": [{"beat_id", "narration_text", "duration_hint_s", '
                '"speaker_id", "emphasis_words"}]}.'
            ),
            user_prompt=json.dumps(
                {
                    "topic": topic,
                    "winning_hook": tournament.winner.model_dump(mode="json"),
                    "outline": outline.model_dump(mode="json"),
                    "few_shot_exemplars": exemplar_ctx,
                    "speaker_roles": speaker_roles,
                }
            ),
            think=False,
            temperature=0.35,
        )
        drafted_beats = [DraftedBeatText.model_validate(b) for b in copy_raw.get("beats", [])]
        if len(drafted_beats) < 2:
            raise ValueError("Pass 3 Copywriter must emit at least 2 beats")

        # Validate anti-slop & cadence; if violated, trigger 1 targeted copy rewrite.
        cadence_notes = await self._enforce_anti_slop_with_repair(
            drafted_beats, profile=profile, exemplar_ctx=exemplar_ctx
        )

        # ------------------------------------------------------------------
        # Pass 4: Cross-Family Critic -> Rewriter (strictly bounded max 2 rounds)
        # ------------------------------------------------------------------
        critique_rounds: list[ScriptCritiqueReport] = []
        for _round_idx in range(self.max_critique_rounds):
            critique_raw = await self.client.chat_json(
                model=self.critic_model,
                system_prompt=(
                    "Pass 4 Cross-Family Critic: Inspect spoken script for weak_hook, flat_pacing, "
                    "unrenderable_abstract_line, or missing_concrete_number. Return strict JSON "
                    '{"approved": bool, "overall_score": 1-10, "flags": [...]}.'
                ),
                user_prompt=json.dumps(
                    {
                        "topic": topic,
                        "beats": [b.model_dump(mode="json") for b in drafted_beats],
                        "verified_claims": [c.model_dump(mode="json") for c in verified_claims],
                    }
                ),
                think=True,
                temperature=0.1,
            )
            report = ScriptCritiqueReport.model_validate(critique_raw)
            critique_rounds.append(report)
            if report.approved or not report.flags:
                break

            flagged_ids = {flag.beat_id for flag in report.flags}
            patch_raw = await self.client.chat_json(
                model=self.drafter_model,
                system_prompt=(
                    "Pass 4 Rewriter: Patch ONLY the flagged beat_ids to fix the critic's issues. "
                    'Zero AI clichés. Return JSON {"patched_beats": [{"beat_id", '
                    '"narration_text", "duration_hint_s", "speaker_id", "emphasis_words"}]}.'
                ),
                user_prompt=json.dumps(
                    {
                        "flags": [f.model_dump(mode="json") for f in report.flags],
                        "current_beats": [
                            b.model_dump(mode="json")
                            for b in drafted_beats
                            if b.beat_id in flagged_ids
                        ],
                    }
                ),
                think=False,
                temperature=0.25,
            )
            patches = {
                p.beat_id: p
                for p in (
                    DraftedBeatText.model_validate(item)
                    for item in patch_raw.get("patched_beats", [])
                )
            }
            for idx, beat in enumerate(drafted_beats):
                if beat.beat_id in flagged_ids and beat.beat_id in patches:
                    drafted_beats[idx] = patches[beat.beat_id]

            # Re-verify anti-slop & cadence after patching!
            cadence_notes = self._check_draft_cadence(drafted_beats)

        # ------------------------------------------------------------------
        # Pass 5: Constrained Visual Director + Style Bible Prompt Expander
        # ------------------------------------------------------------------
        dir_raw = await self.client.chat_json(
            model=self.drafter_model,
            system_prompt=(
                "Pass 5 Constrained Visual Director: Assign each beat a visual_grammar from the "
                "profile allowlist, a registry_block_id strictly from CURATED_REGISTRY_BLOCK_IDS, "
                "camera_motion, multi-speaker speaker_id & delivery_cue, speech_rate (0.80-1.25), "
                "sfx_cue_type, visual_layers (3 depth layers), and a concrete human/object "
                'raw_image_prompt. Return JSON {"directions": [...]}.'
            ),
            user_prompt=json.dumps(
                {
                    "profile_id": profile.profile_id,
                    "allowed_visual_grammars": [g.value for g in profile.allowed_visual_grammars],
                    "curated_registry_block_ids": sorted(CURATED_REGISTRY_BLOCK_IDS),
                    "speaker_roles": speaker_roles,
                    "delivery_cues": sorted(VALID_DELIVERY_CUES),
                    "sfx_cue_types": sorted(VALID_SFX_CUE_TYPES),
                    "beats": [b.model_dump(mode="json") for b in drafted_beats],
                }
            ),
            think=False,
            temperature=0.2,
        )
        directions = {
            d.beat_id: d
            for d in (
                BeatVisualDirection.model_validate(item) for item in dir_raw.get("directions", [])
            )
        }

        story_beats: list[StoryBeat] = []
        allowed_grammars = list(profile.allowed_visual_grammars)
        for idx, drafted in enumerate(drafted_beats):
            direction = directions.get(drafted.beat_id)
            if direction is None:
                fallback_grammar = allowed_grammars[idx % len(allowed_grammars)]
                direction = BeatVisualDirection(
                    beat_id=drafted.beat_id,
                    visual_grammar=fallback_grammar,
                    registry_block_id=(
                        "caption-editorial-emphasis" if idx == 0 else "caption-clip-wipe"
                    ),
                    camera_motion="slow_push_in",
                    speaker_id=drafted.speaker_id,
                    delivery_cue="urgent_hook" if idx == 0 else "curious_reveal",
                    speech_rate=1.06 if idx == 0 else 1.0,
                    raw_image_prompt=f"Editorial studio scene visualizing {drafted.narration_text}",
                    sfx_cue_type="riser" if idx == 0 else "whoosh",
                    visual_layers=["bg_scene_photo", "mid_registry_ui", "fg_u2net_cutout"],
                )

            styled_prompt = expand_style_bible_prompt(direction.raw_image_prompt, profile)
            layers = direction.visual_layers or [
                "layer1_bg_visual",
                f"layer2_ui:{direction.registry_block_id}",
                "layer3_fg_cutout",
            ]
            story_beats.append(
                StoryBeat(
                    beat_id=drafted.beat_id,
                    order=idx,
                    narration_text=drafted.narration_text,
                    duration_hint_s=drafted.duration_hint_s,
                    visual_grammar=direction.visual_grammar,
                    speaker_id=direction.speaker_id,
                    image_prompt=direction.raw_image_prompt,
                    image_prompt_styled=styled_prompt,
                    caption_emphasis_words=drafted.emphasis_words,
                    has_opening_motion=(idx == 0),
                    pattern_interrupt=(idx > 0),
                    is_filler_intro=False,
                    registry_block_id=direction.registry_block_id,
                    camera_motion=direction.camera_motion,
                    delivery_cue=direction.delivery_cue,
                    speech_rate=direction.speech_rate,
                    sfx_cue_type=direction.sfx_cue_type,
                    visual_layers=layers,
                )
            )

        # Ensure VRAM is clean at the end of Pass 5.
        await self.client.unload_model(self.drafter_model)

        default_assets = list(media_assets) or [
            AssetProvenance(
                asset_id=f"{episode_id}-vo-kokoro",
                source_name=profile.voice_blend.engine,
                model_id=profile.voice_blend.models[0],
                license_code=profile.voice_blend.license_code,
                sha256="0" * 64,
                is_audio=True,
                content_id_claim_free=True,
            )
        ]

        spec = StorySpec(
            episode_id=episode_id,
            channel_profile_id=profile.profile_id,
            title=outline.title,
            language_code=profile.language_code,
            target_formats=formats,
            narrative_archetype=outline.narrative_archetype,
            hook_archetype=tournament.winner.archetype,
            visual_grammar_plan=[b.visual_grammar for b in story_beats],
            beats=story_beats,
            provenance=StoryProvenance(
                claims=list(verified_claims),
                media_assets=default_assets,
                contains_realistic_synthetic_media=False,
                all_audio_claim_free=True,
            ),
            seamless_loop=outline.seamless_loop,
            require_factual_claims=bool(verified_claims),
        )

        return MultiPassPipelineResult(
            outline=outline,
            hook_tournament=tournament,
            critique_rounds=critique_rounds,
            cadence_notes=cadence_notes,
            story_spec=spec,
        )

    def _check_draft_cadence(self, drafted_beats: Sequence[DraftedBeatText]) -> list[str]:
        probe_beats = [
            StoryBeat(
                beat_id=b.beat_id,
                order=idx,
                narration_text=b.narration_text,
                duration_hint_s=b.duration_hint_s,
                visual_grammar=VisualGrammar.HYPERFRAMES_KINETIC,
                speaker_id=b.speaker_id,
            )
            for idx, b in enumerate(drafted_beats)
        ]
        return check_anti_slop_and_cadence(probe_beats, target_wpm_range=self.target_wpm_range)

    async def _enforce_anti_slop_with_repair(
        self,
        drafted_beats: list[DraftedBeatText],
        *,
        profile: ChannelProfile,
        exemplar_ctx: dict[str, list[str]],
    ) -> list[str]:
        try:
            return self._check_draft_cadence(drafted_beats)
        except AntiSlopViolationError as first_err:
            repair_raw = await self.client.chat_json(
                model=self.drafter_model,
                system_prompt=(
                    "Anti-Slop Repair: Remove all banned AI clichés, match 145-165 WPM spoken "
                    "cadence, and vary sentence lengths cleanly. Return JSON "
                    '{"beats": [{"beat_id", "narration_text", "duration_hint_s", '
                    '"speaker_id", "emphasis_words"}]}.'
                ),
                user_prompt=json.dumps(
                    {
                        "violation": str(first_err),
                        "profile_id": profile.profile_id,
                        "few_shot_exemplars": exemplar_ctx,
                        "beats": [b.model_dump(mode="json") for b in drafted_beats],
                    }
                ),
                think=False,
                temperature=0.25,
            )
            repaired = [DraftedBeatText.model_validate(b) for b in repair_raw.get("beats", [])]
            if repaired:
                drafted_beats[:] = repaired
            return self._check_draft_cadence(drafted_beats)
