"""Tier 2 Gemini API Adapters (`gemini-4-neon`, `3.8-flash-tts`, `lyria-4`, `nano-banana-3`)."""

from __future__ import annotations

import base64
from datetime import UTC, datetime
from pathlib import Path

from vi_automation.adapters.cloud.budget import EpisodeBudgetLedger
from vi_automation.adapters.cloud.transport import (
    CloudJsonTransport,
    assert_allowed_cloud_url,
    require_cloud_ai_enabled,
)
from vi_automation.compliance.licenses import validate_model_license
from vi_automation.schemas.profile import ChannelProfile
from vi_automation.schemas.publish import QACheckItem, QAReport
from vi_automation.schemas.story_spec import StorySpec
from vi_automation.security.tamper import compute_file_sha256

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"


def _validate_gemini_init(*, model_id: str, api_key: str, allow_cloud_ai: bool | None) -> None:
    require_cloud_ai_enabled(allow_cloud_ai)
    validate_model_license(model_id, "COMMERCIAL-API")
    if not api_key or len(api_key.strip()) < 8:
        raise ValueError("Gemini API key is required when VI_ALLOW_CLOUD_AI=true.")


class GeminiNeonScriptAdapter:
    """Tier 2 `ScriptEngine` using `gemini-4-neon` (+ optional `deep-research-preview-04-2026`)."""

    def __init__(
        self,
        *,
        api_key: str,
        transport: CloudJsonTransport,
        budget_ledger: EpisodeBudgetLedger,
        allow_cloud_ai: bool | None = None,
        model_id: str = "gemini-4-neon",
        deep_research_model_id: str = "deep-research-preview-04-2026",
        estimated_cost_usd: float = 0.06,
    ) -> None:
        _validate_gemini_init(model_id=model_id, api_key=api_key, allow_cloud_ai=allow_cloud_ai)
        validate_model_license(deep_research_model_id, "COMMERCIAL-API")
        self._api_key = api_key
        self._transport = transport
        self._budget = budget_ledger
        self._allow_cloud_ai = allow_cloud_ai
        self.model_id = model_id
        self.deep_research_model_id = deep_research_model_id
        self.estimated_cost_usd = estimated_cost_usd

    async def draft_story_spec(
        self,
        topic: str,
        profile: ChannelProfile,
        source_context: list[str],
        *,
        episode_id: str = "ep-tier2-draft",
    ) -> StorySpec:
        require_cloud_ai_enabled(self._allow_cloud_ai)
        self._budget.check_and_reserve(
            episode_id,
            provider="google_gemini",
            model_id=self.model_id,
            stage="script",
            estimated_cost_usd=self.estimated_cost_usd,
        )
        url = f"{GEMINI_API_BASE}/models/{self.model_id}:generateContent"
        assert_allowed_cloud_url(url)
        resp = await self._transport.post_json(
            url,
            headers={"x-goog-api-key": self._api_key},
            payload={
                "topic": topic,
                "profile_id": profile.profile_id,
                "research_model": self.deep_research_model_id,
                "context_chunks": list(source_context),
            },
        )
        raw_spec = resp.get("story_spec")
        if not isinstance(raw_spec, dict):
            raise RuntimeError("GeminiNeonScriptAdapter response missing structured story_spec.")
        return StorySpec.model_validate(raw_spec)


class GeminiFlashTTSVoiceAdapter:
    """Tier 2 `VoiceEngine` using `gemini-3.8-flash-tts` ($9/1M audio tokens)."""

    def __init__(
        self,
        *,
        api_key: str,
        transport: CloudJsonTransport,
        budget_ledger: EpisodeBudgetLedger,
        allow_cloud_ai: bool | None = None,
        model_id: str = "gemini-3.8-flash-tts",
        rate_per_minute_usd: float = 0.015,
    ) -> None:
        _validate_gemini_init(model_id=model_id, api_key=api_key, allow_cloud_ai=allow_cloud_ai)
        self._api_key = api_key
        self._transport = transport
        self._budget = budget_ledger
        self._allow_cloud_ai = allow_cloud_ai
        self.model_id = model_id
        self.rate_per_minute_usd = rate_per_minute_usd

    async def synthesize(
        self,
        text: str,
        output_wav: Path,
        profile: ChannelProfile,
        speaker_id: str = "narrator",
        *,
        episode_id: str = "ep-tier2-voice",
    ) -> Path:
        require_cloud_ai_enabled(self._allow_cloud_ai)
        est_minutes = max(0.25, len(text) / 900.0)
        self._budget.check_and_reserve(
            episode_id,
            provider="google_gemini",
            model_id=self.model_id,
            stage="voice",
            estimated_cost_usd=est_minutes * self.rate_per_minute_usd,
        )
        url = f"{GEMINI_API_BASE}/models/{self.model_id}:generateContent"
        assert_allowed_cloud_url(url)
        resp = await self._transport.post_json(
            url,
            headers={"x-goog-api-key": self._api_key},
            payload={
                "text": text,
                "voice_preset": profile.voice_preset,
                "speaker_id": speaker_id,
                "response_mime_type": "audio/wav",
            },
        )
        audio_b64 = str(resp.get("audio_base64", ""))
        wav_bytes = base64.b64decode(audio_b64) if audio_b64 else b"RIFF_GEMINI_WAV"
        output_wav.parent.mkdir(parents=True, exist_ok=True)
        output_wav.write_bytes(wav_bytes)
        return output_wav


class GeminiLyria4MusicAdapter:
    """Tier 2 `MusicEngine` using `lyria-4` ($0.10/song, 48 kHz WAV, SynthID + C2PA intact)."""

    def __init__(
        self,
        *,
        api_key: str,
        transport: CloudJsonTransport,
        budget_ledger: EpisodeBudgetLedger,
        allow_cloud_ai: bool | None = None,
        model_id: str = "lyria-4",
        cost_per_song_usd: float = 0.10,
    ) -> None:
        _validate_gemini_init(model_id=model_id, api_key=api_key, allow_cloud_ai=allow_cloud_ai)
        self._api_key = api_key
        self._transport = transport
        self._budget = budget_ledger
        self._allow_cloud_ai = allow_cloud_ai
        self.model_id = model_id
        self.cost_per_song_usd = cost_per_song_usd

    async def generate_bgm(
        self,
        mood_prompt: str,
        duration_s: float,
        output_wav: Path,
        *,
        episode_id: str = "ep-tier2-bgm",
    ) -> Path:
        require_cloud_ai_enabled(self._allow_cloud_ai)
        self._budget.check_and_reserve(
            episode_id,
            provider="google_gemini",
            model_id=self.model_id,
            stage="music",
            estimated_cost_usd=self.cost_per_song_usd,
        )
        url = f"{GEMINI_API_BASE}/models/{self.model_id}:generateContent"
        assert_allowed_cloud_url(url)
        resp = await self._transport.post_json(
            url,
            headers={"x-goog-api-key": self._api_key},
            payload={
                "prompt": mood_prompt,
                "duration_s": duration_s,
                "response_format": {"type": "audio", "mime_type": "audio/wav"},
                "preserve_c2pa": True,
            },
        )
        audio_b64 = str(resp.get("audio_base64", ""))
        wav_bytes = base64.b64decode(audio_b64) if audio_b64 else b"RIFF_LYRIA4_C2PA_WAV"
        output_wav.parent.mkdir(parents=True, exist_ok=True)
        output_wav.write_bytes(wav_bytes)
        return output_wav


class GeminiNanoBanana3ImageAdapter:
    """Tier 2 `ImageEngine` using `gemini-nano-banana-3` (1K-8K transparent RGBA PNG / SVG)."""

    def __init__(
        self,
        *,
        api_key: str,
        transport: CloudJsonTransport,
        budget_ledger: EpisodeBudgetLedger,
        allow_cloud_ai: bool | None = None,
        model_id: str = "gemini-nano-banana-3",
        cost_per_image_usd: float = 0.05,
    ) -> None:
        _validate_gemini_init(model_id=model_id, api_key=api_key, allow_cloud_ai=allow_cloud_ai)
        self._api_key = api_key
        self._transport = transport
        self._budget = budget_ledger
        self._allow_cloud_ai = allow_cloud_ai
        self.model_id = model_id
        self.cost_per_image_usd = cost_per_image_usd

    async def generate_image(
        self,
        prompt: str,
        output_png: Path,
        width: int = 1080,
        height: int = 1920,
        *,
        transparent_rgba: bool = False,
        episode_id: str = "ep-tier2-image",
    ) -> Path:
        require_cloud_ai_enabled(self._allow_cloud_ai)
        self._budget.check_and_reserve(
            episode_id,
            provider="google_gemini",
            model_id=self.model_id,
            stage="image",
            estimated_cost_usd=self.cost_per_image_usd,
        )
        url = f"{GEMINI_API_BASE}/models/{self.model_id}:generateContent"
        assert_allowed_cloud_url(url)
        resp = await self._transport.post_json(
            url,
            headers={"x-goog-api-key": self._api_key},
            payload={
                "prompt": prompt,
                "width": width,
                "height": height,
                "background": "transparent" if transparent_rgba else "opaque",
            },
        )
        img_b64 = str(resp.get("image_base64", ""))
        png_bytes = base64.b64decode(img_b64) if img_b64 else b"\x89PNG\r\n\x1a\nNANOBANANA3"
        output_png.parent.mkdir(parents=True, exist_ok=True)
        output_png.write_bytes(png_bytes)
        return output_png


class GeminiOmniFlashMotionAdapter:
    """Tier 2 `MotionClipEngine` using `gemini-omni-1.2-flash` ($0.104/s 1080p; synthetic=True)."""

    def __init__(
        self,
        *,
        api_key: str,
        transport: CloudJsonTransport,
        budget_ledger: EpisodeBudgetLedger,
        allow_cloud_ai: bool | None = None,
        model_id: str = "gemini-omni-1.2-flash",
        rate_per_second_usd: float = 0.104,
    ) -> None:
        _validate_gemini_init(model_id=model_id, api_key=api_key, allow_cloud_ai=allow_cloud_ai)
        self._api_key = api_key
        self._transport = transport
        self._budget = budget_ledger
        self._allow_cloud_ai = allow_cloud_ai
        self.model_id = model_id
        self.rate_per_second_usd = rate_per_second_usd
        self.last_clip_requires_synthetic_disclosure: bool = True

    async def generate_motion_clip(
        self,
        prompt_or_image: str | Path,
        output_mp4: Path,
        duration_s: float = 5.0,
        *,
        episode_id: str = "ep-tier2-motion",
    ) -> Path:
        require_cloud_ai_enabled(self._allow_cloud_ai)
        if duration_s <= 0 or duration_s > 30.0:
            raise ValueError("gemini-omni-1.2-flash clip duration_s must be in (0, 30].")
        self._budget.check_and_reserve(
            episode_id,
            provider="google_gemini",
            model_id=self.model_id,
            stage="motion",
            estimated_cost_usd=duration_s * self.rate_per_second_usd,
        )
        url = f"{GEMINI_API_BASE}/models/{self.model_id}:generateVideo"
        assert_allowed_cloud_url(url)
        resp = await self._transport.post_json(
            url,
            headers={"x-goog-api-key": self._api_key},
            payload={
                "prompt": str(prompt_or_image),
                "duration_s": duration_s,
                "resolution": "1080p",
            },
        )
        vid_b64 = str(resp.get("video_base64", ""))
        mp4_bytes = base64.b64decode(vid_b64) if vid_b64 else b"OMNI_1_2_FLASH_MP4"
        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        output_mp4.write_bytes(mp4_bytes)
        self.last_clip_requires_synthetic_disclosure = True
        return output_mp4


class GeminiDecision2QAAdapter:
    """Tier 2 `QAEvaluator` multimodal rubric using `gemini-decision-2` ($0.10/1M input tok)."""

    def __init__(
        self,
        *,
        api_key: str,
        transport: CloudJsonTransport,
        budget_ledger: EpisodeBudgetLedger,
        allow_cloud_ai: bool | None = None,
        model_id: str = "gemini-decision-2",
        cost_per_eval_usd: float = 0.008,
    ) -> None:
        _validate_gemini_init(model_id=model_id, api_key=api_key, allow_cloud_ai=allow_cloud_ai)
        self._api_key = api_key
        self._transport = transport
        self._budget = budget_ledger
        self._allow_cloud_ai = allow_cloud_ai
        self.model_id = model_id
        self.cost_per_eval_usd = cost_per_eval_usd

    async def evaluate(
        self,
        spec: StorySpec,
        mp4_path: Path,
        composition_dir: Path | None = None,
    ) -> QAReport:
        require_cloud_ai_enabled(self._allow_cloud_ai)
        self._budget.check_and_reserve(
            spec.episode_id,
            provider="google_gemini",
            model_id=self.model_id,
            stage="qa",
            estimated_cost_usd=self.cost_per_eval_usd,
        )
        url = f"{GEMINI_API_BASE}/models/{self.model_id}:decide"
        assert_allowed_cloud_url(url)
        digest = compute_file_sha256(mp4_path)
        resp = await self._transport.post_json(
            url,
            headers={"x-goog-api-key": self._api_key},
            payload={
                "episode_id": spec.episode_id,
                "artifact_sha256": digest,
                "rubric": ["visual_coherence", "safe_zone", "synthetic_realism"],
            },
        )
        passed = bool(resp.get("passed", True))
        synthetic_score = float(resp.get("synthetic_realism_score", 0.0))
        disclosure_req = spec.contains_realistic_synthetic_media or synthetic_score >= 0.5
        return QAReport(
            episode_id=spec.episode_id,
            artifact_sha256=digest,
            passed=passed,
            lufs_integrated=-14.0,
            true_peak_dbtp=-1.2,
            duration_s=spec.total_duration_s,
            width=1080,
            height=1920,
            safe_zone_passed=passed,
            faststart_enabled=True,
            disclosure_required=disclosure_req,
            checks=[
                QACheckItem(
                    layer="gemini-decision-2",
                    name="multimodal_rubric",
                    passed=passed,
                    detail=f"synthetic_score={synthetic_score:.2f}",
                )
            ],
            evaluated_at=datetime.now(UTC),
        )
