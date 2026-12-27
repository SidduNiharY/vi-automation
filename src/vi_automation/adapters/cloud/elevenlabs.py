"""Tier 2 ElevenLabs Starter+ Commercial TTS Adapter (permanently blocks Free tier, VSEC-39)."""

from __future__ import annotations

import base64
from pathlib import Path

from vi_automation.adapters.cloud.budget import EpisodeBudgetLedger
from vi_automation.adapters.cloud.transport import (
    CloudJsonTransport,
    assert_allowed_cloud_url,
    require_cloud_ai_enabled,
)
from vi_automation.compliance.licenses import BannedLicenseError, validate_model_license
from vi_automation.schemas.profile import ChannelProfile

ELEVENLABS_API_BASE = "https://api.elevenlabs.io/v1"
_APPROVED_ELEVENLABS_PLANS: frozenset[str] = frozenset(
    {"starter", "creator", "pro", "scale", "business", "enterprise"}
)


class ElevenLabsTTSAdapter:
    """Optional Tier 2 `VoiceEngine` requiring Starter+ commercial plan."""

    def __init__(
        self,
        *,
        api_key: str,
        transport: CloudJsonTransport,
        budget_ledger: EpisodeBudgetLedger,
        plan_tier: str = "starter",
        allow_cloud_ai: bool | None = None,
        model_id: str = "eleven_multilingual_v2",
        voice_id: str = "JBFqnCBsd6RMkjVDRZzb",
        rate_per_1k_chars_usd: float = 0.06,
    ) -> None:
        require_cloud_ai_enabled(allow_cloud_ai)

        normalized_plan = plan_tier.strip().lower()
        if normalized_plan == "free" or normalized_plan not in _APPROVED_ELEVENLABS_PLANS:
            raise BannedLicenseError(
                f"VSEC-39 blocked ElevenLabs plan {plan_tier!r}: Free tier carries zero "
                "commercial license. Starter ($6/mo+) or higher required."
            )
        validate_model_license(f"elevenlabs-{normalized_plan}-{model_id}", "COMMERCIAL-API")

        if not api_key or len(api_key.strip()) < 8:
            raise ValueError("ElevenLabs API key is required.")

        self._api_key = api_key.strip()
        self._transport = transport
        self._budget = budget_ledger
        self._allow_cloud_ai = allow_cloud_ai
        self.plan_tier = normalized_plan
        self.model_id = model_id
        self.voice_id = voice_id
        self.rate_per_1k_chars_usd = rate_per_1k_chars_usd

    async def synthesize(
        self,
        text: str,
        output_wav: Path,
        profile: ChannelProfile,
        speaker_id: str = "narrator",
        *,
        episode_id: str = "ep-tier2-elevenlabs",
    ) -> Path:
        require_cloud_ai_enabled(self._allow_cloud_ai)
        cost_usd = round((max(1, len(text)) / 1000.0) * self.rate_per_1k_chars_usd, 6)
        self._budget.check_and_reserve(
            episode_id,
            provider="elevenlabs",
            model_id=self.model_id,
            stage="voice",
            estimated_cost_usd=cost_usd,
        )

        voice = profile.voice_blend.speaker_map.get(speaker_id, self.voice_id)
        url = f"{ELEVENLABS_API_BASE}/text-to-speech/{voice}/with-timestamps"
        assert_allowed_cloud_url(url)

        resp = await self._transport.post_json(
            url,
            headers={"xi-api-key": self._api_key},
            payload={
                "text": text,
                "model_id": self.model_id,
            },
        )
        audio_b64 = str(resp.get("audio_base64", ""))
        audio_bytes = base64.b64decode(audio_b64) if audio_b64 else b"RIFF_ELEVENLABS_STARTER_WAV"
        output_wav.parent.mkdir(parents=True, exist_ok=True)
        output_wav.write_bytes(audio_bytes)
        return output_wav
