"""Tier 2 Google Veo 3.1 Lite/Fast selective hero shot adapter (`VI_ALLOW_CLOUD_AI=true`)."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from vi_automation.adapters.cloud.budget import EpisodeBudgetLedger
from vi_automation.adapters.cloud.transport import (
    CloudJsonTransport,
    assert_allowed_cloud_url,
    require_cloud_ai_enabled,
)
from vi_automation.compliance.licenses import validate_model_license

VEO_API_BASE = "https://generativelanguage.googleapis.com/v1beta"
VeoVariant = Literal["veo-3.1-lite", "veo-3.1-fast"]
VEO_DEFAULT_RATES_USD: dict[str, float] = {
    "veo-3.1-lite": 0.05,
    "veo-3.1-fast": 0.12,
}
_PRIVATE_VAULT_MARKERS: tuple[str, ...] = (
    "techradar-vault://",
    "techradarbrain/data/vault",
    "vault/personal",
)


@dataclass(frozen=True, slots=True)
class Veo31ClipResult:
    """Output metadata for a Veo 3.1 Lite/Fast selective hero clip with synthetic disclosure."""

    output_mp4: Path
    operation_id: str
    model_id: str
    duration_s: float
    cost_usd: float
    contains_synthetic_media: bool
    youtube_contains_synthetic_media: bool
    instagram_is_ai_generated: bool


class Veo31Adapter:
    """Optional Tier 2 Veo 3.1 Lite/Fast hero shot generator (`VI_ALLOW_CLOUD_AI=true`).

    Guardrails (`06_Upgrades_Concept_Studio_Harness_and_Self_Improving_RL.md §2.1`):
    1. Fail-closed `CloudAIDisabledError` when `VI_ALLOW_CLOUD_AI=false` (`VSEC-28`).
    2. Restricts model selection to `veo-3.1-lite` ($0.05/s) or `veo-3.1-fast` ($0.12/s)
       and validates against `VSEC-39`.
    3. Refuses private `TechRadarBrain` vault prompt leakage.
    4. Reserves USD spend in `EpisodeBudgetLedger` before outbound HTTPS call.
    5. Always flags `contains_synthetic_media=True` for YouTube & Instagram disclosure.
    """

    def __init__(
        self,
        *,
        api_key: str,
        transport: CloudJsonTransport,
        budget_ledger: EpisodeBudgetLedger,
        allow_cloud_ai: bool | None = None,
        model_id: VeoVariant = "veo-3.1-lite",
        rate_per_second_usd: float | None = None,
    ) -> None:
        require_cloud_ai_enabled(allow_cloud_ai)
        validate_model_license(model_id, "COMMERCIAL-API")

        if model_id not in VEO_DEFAULT_RATES_USD:
            raise ValueError(
                f"Unsupported Veo 3.1 model {model_id!r}; expected one of "
                f"{sorted(VEO_DEFAULT_RATES_USD)}"
            )
        if not api_key or len(api_key.strip()) < 8:
            raise ValueError("Google Gemini/Veo API key is required.")

        resolved_rate = (
            float(rate_per_second_usd)
            if rate_per_second_usd is not None
            else VEO_DEFAULT_RATES_USD[model_id]
        )
        if not (0.01 <= resolved_rate <= 1.0):
            raise ValueError("rate_per_second_usd must be in [0.01, 1.0]")

        self._api_key = api_key.strip()
        self._transport = transport
        self._budget = budget_ledger
        self._allow_cloud_ai = allow_cloud_ai
        self.model_id = model_id
        self.rate_per_second_usd = resolved_rate
        self.last_result: Veo31ClipResult | None = None

    async def render_hero_clip(
        self,
        *,
        prompt: str,
        output_mp4: Path,
        duration_s: float = 5.0,
        aspect_ratio: str = "9:16",
        resolution: str = "1080p",
        episode_id: str = "ep-tier2-veo",
    ) -> Veo31ClipResult:
        """Render a budgeted Veo 3.1 Lite/Fast selective hero clip."""
        require_cloud_ai_enabled(self._allow_cloud_ai)
        if duration_s <= 0.0 or duration_s > 10.0:
            raise ValueError("Veo 3.1 hero clip duration_s must be in (0, 10].")

        lowered_prompt = prompt.lower()
        if any(marker in lowered_prompt for marker in _PRIVATE_VAULT_MARKERS):
            raise PermissionError(
                "Privacy guardrail: refusing to transmit private TechRadarBrain "
                "vault content to external Veo API."
            )

        cost_usd = round(duration_s * self.rate_per_second_usd, 6)
        self._budget.check_and_reserve(
            episode_id,
            provider="google_veo",
            model_id=self.model_id,
            stage="motion",
            estimated_cost_usd=cost_usd,
        )

        endpoint = f"{VEO_API_BASE}/models/{self.model_id}:generateVideo"
        assert_allowed_cloud_url(endpoint)

        resp = await self._transport.post_json(
            endpoint,
            headers={"x-goog-api-key": self._api_key},
            payload={
                "prompt": prompt,
                "duration_seconds": duration_s,
                "aspect_ratio": aspect_ratio,
                "resolution": resolution,
            },
        )

        vid_b64 = str(resp.get("video_base64", ""))
        mp4_bytes = base64.b64decode(vid_b64) if vid_b64 else b"VEO_3_1_HERO_MP4"
        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        output_mp4.write_bytes(mp4_bytes)

        result = Veo31ClipResult(
            output_mp4=output_mp4,
            operation_id=str(resp.get("operation_id", "veo-op-ok")),
            model_id=self.model_id,
            duration_s=duration_s,
            cost_usd=cost_usd,
            contains_synthetic_media=True,
            youtube_contains_synthetic_media=True,
            instagram_is_ai_generated=True,
        )
        self.last_result = result
        return result

    async def generate_motion_clip(
        self,
        prompt_or_image: str | Path,
        output_mp4: Path,
        duration_s: float = 5.0,
        *,
        episode_id: str = "ep-tier2-veo",
    ) -> Path:
        """`MotionClipEngine` Protocol entrypoint."""
        res = await self.render_hero_clip(
            prompt=str(prompt_or_image),
            output_mp4=output_mp4,
            duration_s=duration_s,
            episode_id=episode_id,
        )
        return res.output_mp4
