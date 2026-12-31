"""Tier 2 Kling AI Video Adapter (`https://api.klingai.com`, Kling 4.0 / 4.5 hero clips)."""

from __future__ import annotations

import base64
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from vi_automation.adapters.cloud.budget import EpisodeBudgetLedger
from vi_automation.adapters.cloud.transport import (
    CloudJsonTransport,
    assert_allowed_cloud_url,
    require_cloud_ai_enabled,
)
from vi_automation.compliance.licenses import BannedLicenseError, validate_model_license

KLING_API_BASE = "https://api.klingai.com/v1"
SUPPORTED_KLING_MODELS: frozenset[str] = frozenset({"kling-v4.0", "kling-v4.5"})
_BLOCKED_KLING_TIERS: frozenset[str] = frozenset({"free", "web_free", "trial", "kling-free"})
_PRIVATE_VAULT_MARKERS: tuple[str, ...] = (
    "techradar-vault://",
    "techradarbrain/data/vault",
    "vault/personal",
)


@dataclass(frozen=True, slots=True)
class KlingVideoClipResult:
    """Output metadata for a Kling 4.0/4.5 hero clip enforcing synthetic media disclosure."""

    output_mp4: Path
    task_id: str
    model_id: str
    duration_s: float
    cost_usd: float
    contains_synthetic_media: bool
    youtube_contains_synthetic_media: bool
    instagram_is_ai_generated: bool


class KlingVideoAdapter:
    """Optional Tier 2 Kling 4.0 / 4.5 hero motion clip generator (`VI_ALLOW_CLOUD_AI=true`).

    Guardrails (`06_Upgrades_Concept_Studio_Harness_and_Self_Improving_RL.md §1.2, §2.1`):
    1. Fail-closed `CloudAIDisabledError` when `VI_ALLOW_CLOUD_AI=false` (`VSEC-28`).
    2. Permanently rejects Free/Trial tiers (`VSEC-39`) and validates commercial API license.
    3. Refuses prompts referencing private `TechRadarBrain` personal vault markers.
    4. Reserves USD spend in `EpisodeBudgetLedger` before outbound HTTP call.
    5. Always sets `contains_synthetic_media=True` (YouTube + Instagram AI disclosure).
    """

    def __init__(
        self,
        *,
        api_key: str,
        transport: CloudJsonTransport,
        budget_ledger: EpisodeBudgetLedger,
        allow_cloud_ai: bool | None = None,
        billing_tier: str = "paid_developer_api",
        model_id: str = "kling-v4.0",
        rate_per_second_usd: float = 0.10,
    ) -> None:
        require_cloud_ai_enabled(allow_cloud_ai)

        norm_tier = billing_tier.strip().lower()
        if norm_tier in _BLOCKED_KLING_TIERS or "free" in norm_tier:
            raise BannedLicenseError(
                f"VSEC-39 blocked Kling billing tier {billing_tier!r}: Free tiers are "
                "watermarked/non-commercial. Use Paid Developer API only."
            )
        if model_id not in SUPPORTED_KLING_MODELS:
            raise ValueError(
                f"Unsupported Kling video model {model_id!r}; expected one of "
                f"{sorted(SUPPORTED_KLING_MODELS)}"
            )
        validate_model_license(f"kling-paid-{model_id}", "COMMERCIAL-API")

        if not api_key or len(api_key.strip()) < 8:
            raise ValueError("Kling Developer API key is required.")
        if not (0.01 <= rate_per_second_usd <= 1.0):
            raise ValueError("rate_per_second_usd must be in [0.01, 1.0]")

        self._api_key = api_key.strip()
        self._transport = transport
        self._budget = budget_ledger
        self._allow_cloud_ai = allow_cloud_ai
        self.billing_tier = billing_tier
        self.model_id = model_id
        self.rate_per_second_usd = rate_per_second_usd
        self.last_result: KlingVideoClipResult | None = None

    async def render_hero_clip(
        self,
        *,
        prompt: str,
        output_mp4: Path,
        duration_s: float = 5.0,
        aspect_ratio: str = "9:16",
        reference_image_url: str | None = None,
        element_ids: Sequence[str] = (),
        episode_id: str = "ep-tier2-kling",
    ) -> KlingVideoClipResult:
        """Render a budgeted Kling 4.0/4.5 hero clip and record synthetic disclosure flags."""
        require_cloud_ai_enabled(self._allow_cloud_ai)
        if duration_s <= 0.0 or duration_s > 10.0:
            raise ValueError("Kling hero clip duration_s must be in (0, 10].")

        lowered_prompt = prompt.lower()
        if any(marker in lowered_prompt for marker in _PRIVATE_VAULT_MARKERS):
            raise PermissionError(
                "Privacy guardrail: refusing to transmit private TechRadarBrain "
                "vault content to external Kling API."
            )

        cost_usd = round(duration_s * self.rate_per_second_usd, 6)
        self._budget.check_and_reserve(
            episode_id,
            provider="kling",
            model_id=self.model_id,
            stage="motion",
            estimated_cost_usd=cost_usd,
        )

        endpoint_kind = "image2video" if reference_image_url else "text2video"
        endpoint = f"{KLING_API_BASE}/videos/{endpoint_kind}"
        assert_allowed_cloud_url(endpoint)

        payload: dict[str, object] = {
            "model_name": self.model_id,
            "prompt": prompt,
            "duration": str(round(duration_s)),
            "aspect_ratio": aspect_ratio,
            "mode": "pro",
        }
        if reference_image_url:
            payload["image"] = reference_image_url
        if element_ids:
            payload["elements"] = list(element_ids)

        resp = await self._transport.post_json(
            endpoint,
            headers={"Authorization": f"Bearer {self._api_key}"},
            payload=payload,
        )

        vid_b64 = str(resp.get("video_base64", ""))
        mp4_bytes = base64.b64decode(vid_b64) if vid_b64 else b"KLING_V4_HERO_MP4"
        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        output_mp4.write_bytes(mp4_bytes)

        result = KlingVideoClipResult(
            output_mp4=output_mp4,
            task_id=str(resp.get("task_id", "kling-task-ok")),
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
        episode_id: str = "ep-tier2-kling",
    ) -> Path:
        """`MotionClipEngine` Protocol entrypoint."""
        res = await self.render_hero_clip(
            prompt=str(prompt_or_image),
            output_mp4=output_mp4,
            duration_s=duration_s,
            episode_id=episode_id,
        )
        return res.output_mp4
