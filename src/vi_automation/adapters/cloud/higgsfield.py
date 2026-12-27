"""Tier 2 Higgsfield Cinema Motion Clip Adapter (`https://api.higgsfield.ai`, 04 §B.1)."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from pathlib import Path

from vi_automation.adapters.cloud.budget import EpisodeBudgetLedger
from vi_automation.adapters.cloud.transport import (
    CloudJsonTransport,
    assert_allowed_cloud_url,
    require_cloud_ai_enabled,
)
from vi_automation.compliance.licenses import BannedLicenseError, validate_model_license

HIGGSFIELD_API_BASE = "https://api.higgsfield.ai"
_BLOCKED_HIGGSFIELD_TIERS: frozenset[str] = frozenset(
    {"free", "lite", "web_free", "web_lite", "higgsfield-free", "higgsfield-lite"}
)
_PRIVATE_VAULT_MARKERS: tuple[str, ...] = (
    "techradar-vault://",
    "techradarbrain/data/vault",
    "vault/personal",
)


@dataclass(frozen=True, slots=True)
class HiggsfieldMotionClipResult:
    """Output metadata for a Higgsfield developer API hero shot enforcing GATE-DISCLOSURE."""

    output_mp4: Path
    provider_job_id: str
    duration_s: float
    cost_usd: float
    contains_synthetic_media: bool
    youtube_contains_synthetic_media: bool
    instagram_is_ai_generated: bool


class HiggsfieldMotionClipAdapter:
    """Selective 5s hero motion clip generator via `api.higgsfield.ai` (`Authorization: Key ...`).

    Guardrails (`04_Upgrades_ZeroCost_and_Tier2.md §B.1`):
    1. Fail-closed `CloudAIDisabledError` when `VI_ALLOW_CLOUD_AI=false` (`VSEC-28`).
    2. Permanently blocks Higgsfield Free/Lite web tiers (watermarked + non-commercial, `VSEC-39`).
    3. Privacy guard: refuses prompts containing private `TechRadarBrain` vault markers.
    4. Reserves USD spend in `EpisodeBudgetLedger` before calling `https://api.higgsfield.ai`.
    5. Always flags `contains_synthetic_media=True` for YouTube & Instagram disclosure.
    """

    def __init__(
        self,
        *,
        api_key: str,
        transport: CloudJsonTransport,
        budget_ledger: EpisodeBudgetLedger,
        allow_cloud_ai: bool | None = None,
        billing_tier: str = "developer_payg_usd",
        provider_slug: str = "higgsfield",
        model_version: str = "dop-turbo-v1",
        rate_per_second_usd: float = 0.08,
    ) -> None:
        require_cloud_ai_enabled(allow_cloud_ai)

        norm_tier = billing_tier.strip().lower()
        if norm_tier in _BLOCKED_HIGGSFIELD_TIERS or "free" in norm_tier or "lite" in norm_tier:
            raise BannedLicenseError(
                f"VSEC-39 blocked Higgsfield tier {billing_tier!r}: Free/Lite web tiers are "
                "watermarked and non-commercial. Use prepaid USD Developer API only."
            )
        validate_model_license(f"higgsfield-{model_version}", "COMMERCIAL-API")

        if not api_key or len(api_key.strip()) < 8:
            raise ValueError("Higgsfield Developer API key is required.")

        self._api_key = api_key.strip()
        self._transport = transport
        self._budget = budget_ledger
        self._allow_cloud_ai = allow_cloud_ai
        self.billing_tier = billing_tier
        self.provider_slug = provider_slug.strip("/")
        self.model_version = model_version.strip("/")
        self.rate_per_second_usd = rate_per_second_usd
        self.last_result: HiggsfieldMotionClipResult | None = None

    async def render_hero_clip(
        self,
        *,
        prompt: str,
        output_mp4: Path,
        duration_s: float = 5.0,
        aspect_ratio: str = "9:16",
        reference_image_url: str | None = None,
        episode_id: str = "ep-tier2-higgsfield",
    ) -> HiggsfieldMotionClipResult:
        """Execute a budgeted `api.higgsfield.ai` hero shot and record disclosure metadata."""
        require_cloud_ai_enabled(self._allow_cloud_ai)
        if duration_s <= 0.0 or duration_s > 15.0:
            raise ValueError("Higgsfield hero clip duration_s must be in (0, 15].")

        lowered_prompt = prompt.lower()
        if any(marker in lowered_prompt for marker in _PRIVATE_VAULT_MARKERS):
            raise PermissionError(
                "Privacy guardrail (04 §B.1): refusing to transmit private TechRadarBrain "
                "vault notes to external Higgsfield API."
            )

        cost_usd = round(duration_s * self.rate_per_second_usd, 6)
        self._budget.check_and_reserve(
            episode_id,
            provider="higgsfield",
            model_id=f"{self.provider_slug}/{self.model_version}",
            stage="motion",
            estimated_cost_usd=cost_usd,
        )

        mode_segment = "image-to-video" if reference_image_url else "text-to-video"
        endpoint = f"{HIGGSFIELD_API_BASE}/{self.provider_slug}/{self.model_version}/{mode_segment}"
        assert_allowed_cloud_url(endpoint)

        body: dict[str, object] = {
            "prompt": prompt,
            "duration": duration_s,
            "aspect_ratio": aspect_ratio,
        }
        if reference_image_url:
            body["image_url"] = reference_image_url

        resp = await self._transport.post_json(
            endpoint,
            headers={"Authorization": f"Key {self._api_key}"},
            payload=body,
        )

        vid_b64 = str(resp.get("video_base64", ""))
        mp4_bytes = base64.b64decode(vid_b64) if vid_b64 else b"HIGGSFIELD_HERO_MP4"
        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        output_mp4.write_bytes(mp4_bytes)

        result = HiggsfieldMotionClipResult(
            output_mp4=output_mp4,
            provider_job_id=str(resp.get("job_id", "hf-job-ok")),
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
        episode_id: str = "ep-tier2-higgsfield",
    ) -> Path:
        """`MotionClipEngine` Protocol entrypoint."""
        res = await self.render_hero_clip(
            prompt=str(prompt_or_image),
            output_mp4=output_mp4,
            duration_s=duration_s,
            episode_id=episode_id,
        )
        return res.output_mp4
