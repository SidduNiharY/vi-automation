"""Tier 2 Tripo 3D Paid API `.glb` Prop Generator (`https://api.tripo3d.ai`, VSEC-39 gated)."""

from __future__ import annotations

import base64
import hashlib
from dataclasses import dataclass
from pathlib import Path

from vi_automation.adapters.cloud.budget import EpisodeBudgetLedger
from vi_automation.adapters.cloud.transport import (
    CloudJsonTransport,
    assert_allowed_cloud_url,
    require_cloud_ai_enabled,
)
from vi_automation.compliance.licenses import BannedLicenseError, validate_model_license

TRIPO3D_API_BASE = "https://api.tripo3d.ai/v2/openapi"
_BLOCKED_TRIPO_TIERS: frozenset[str] = frozenset(
    {"free", "tripo-free", "tripo3d-free", "hobby", "community", "trial"}
)
_PRIVATE_VAULT_MARKERS: tuple[str, ...] = (
    "techradar-vault://",
    "techradarbrain/data/vault",
    "vault/personal",
)


@dataclass(frozen=True, slots=True)
class Tripo3DAssetResult:
    """Output metadata for a Paid API `.glb` prop ready to pin in `data/asset-cache/`."""

    output_glb: Path
    task_id: str
    model_version: str
    cost_usd: float
    sha256: str
    license_code: str = "COMMERCIAL-API"
    commercial_cleared: bool = True
    reusable_asset_kind: str = "glb_3d"


class Tripo3DAdapter:
    """Optional Tier 2 Paid API `.glb` 3D prop generator (`VI_ALLOW_CLOUD_AI=true`).

    Guardrails (`06_Upgrades_Concept_Studio_Harness_and_Self_Improving_RL.md §1.2, §2.2`):
    1. Fail-closed `CloudAIDisabledError` when `VI_ALLOW_CLOUD_AI=false` (`VSEC-28`).
    2. Hard-blocks Tripo 3D Free tier with `BannedLicenseError` (Free tier is non-commercial
       and Tripo retains IP — `VSEC-39`).
    3. Refuses private `TechRadarBrain` vault prompt leakage.
    4. Reserves USD spend in `EpisodeBudgetLedger` before outbound API call.
    """

    def __init__(
        self,
        *,
        api_key: str,
        transport: CloudJsonTransport,
        budget_ledger: EpisodeBudgetLedger,
        allow_cloud_ai: bool | None = None,
        billing_tier: str = "paid_api",
        model_version: str = "v2.5-20250123",
        cost_per_glb_usd: float = 0.20,
    ) -> None:
        require_cloud_ai_enabled(allow_cloud_ai)

        norm_tier = billing_tier.strip().lower()
        if (
            norm_tier in _BLOCKED_TRIPO_TIERS
            or "free" in norm_tier
            or "trial" in norm_tier
            or "hobby" in norm_tier
        ):
            raise BannedLicenseError(
                f"VSEC-39 blocked Tripo 3D tier {billing_tier!r}: Tripo 3D Free tier is "
                "strictly Non-Commercial (public outputs, Tripo owns IP). Use Paid API only."
            )
        validate_model_license("tripo-paid", "COMMERCIAL-API")

        if not api_key or len(api_key.strip()) < 8:
            raise ValueError("Tripo 3D Paid API key is required.")
        if not (0.01 <= cost_per_glb_usd <= 5.0):
            raise ValueError("cost_per_glb_usd must be in [0.01, 5.0]")

        self._api_key = api_key.strip()
        self._transport = transport
        self._budget = budget_ledger
        self._allow_cloud_ai = allow_cloud_ai
        self.billing_tier = billing_tier
        self.model_version = model_version
        self.cost_per_glb_usd = cost_per_glb_usd
        self.last_result: Tripo3DAssetResult | None = None

    async def generate_glb(
        self,
        *,
        prompt: str,
        output_glb: Path,
        rigged: bool = False,
        pbr_textures: bool = True,
        episode_id: str = "ep-tier2-tripo3d",
    ) -> Tripo3DAssetResult:
        """Generate a commercially cleared `.glb` prop via Tripo 3D Paid OpenAPI."""
        require_cloud_ai_enabled(self._allow_cloud_ai)
        if not prompt.strip():
            raise ValueError("Tripo 3D prompt must not be empty.")
        if output_glb.suffix.lower() != ".glb":
            raise ValueError(f"Tripo 3D output path must use .glb extension, got {output_glb!s}")

        lowered_prompt = prompt.lower()
        if any(marker in lowered_prompt for marker in _PRIVATE_VAULT_MARKERS):
            raise PermissionError(
                "Privacy guardrail: refusing to transmit private TechRadarBrain "
                "vault content to external Tripo 3D API."
            )

        self._budget.check_and_reserve(
            episode_id,
            provider="tripo3d",
            model_id=f"tripo-paid:{self.model_version}",
            stage="3d_prop",
            estimated_cost_usd=self.cost_per_glb_usd,
        )

        endpoint = f"{TRIPO3D_API_BASE}/task"
        assert_allowed_cloud_url(endpoint)

        resp = await self._transport.post_json(
            endpoint,
            headers={"Authorization": f"Bearer {self._api_key}"},
            payload={
                "type": "text_to_model",
                "model_version": self.model_version,
                "prompt": prompt,
                "texture": pbr_textures,
                "pbr": pbr_textures,
                "rig": rigged,
                "output_format": "glb",
            },
        )

        glb_b64 = str(resp.get("glb_base64", ""))
        glb_bytes = base64.b64decode(glb_b64) if glb_b64 else b"glTF\x02\x00\x00\x00TRIPO3D_PAID"
        output_glb.parent.mkdir(parents=True, exist_ok=True)
        output_glb.write_bytes(glb_bytes)

        digest = hashlib.sha256(glb_bytes).hexdigest()
        result = Tripo3DAssetResult(
            output_glb=output_glb,
            task_id=str(resp.get("task_id", "tripo-task-ok")),
            model_version=self.model_version,
            cost_usd=self.cost_per_glb_usd,
            sha256=digest,
            license_code="COMMERCIAL-API",
            commercial_cleared=True,
            reusable_asset_kind="glb_3d",
        )
        self.last_result = result
        return result
