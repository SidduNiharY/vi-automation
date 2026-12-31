"""VSEC-28 fail-closed dual-tier adapter router with VSEC-39 model validation."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Literal

from vi_automation.compliance.licenses import validate_model_license

TierName = Literal["free_local", "pro_monetized"]


class CloudAIDisabledError(PermissionError):
    """Raised when Tier 2 cloud AI is requested while VI_ALLOW_CLOUD_AI is false (VSEC-28)."""


@dataclass(frozen=True, slots=True)
class ModelSelection:
    """Declared model ID and license validated against VSEC-39 prior to routing."""

    role: str
    model_id: str
    license_code: str


@dataclass(frozen=True, slots=True)
class AdapterConfig:
    """Runtime adapter selection config defaulting strictly to Tier 1 ($0, local)."""

    tier: TierName = "free_local"
    allow_cloud_ai: bool = False
    episode_budget_usd: float = 0.0
    models: tuple[ModelSelection, ...] = field(default_factory=tuple)

    @classmethod
    def from_env(cls, tier: TierName = "free_local") -> AdapterConfig:
        raw_flag = os.environ.get("VI_ALLOW_CLOUD_AI", "false").strip().lower()
        allow_cloud = raw_flag == "true"
        return cls(tier=tier, allow_cloud_ai=allow_cloud)


@dataclass(frozen=True, slots=True)
class ResolvedTierSpec:
    """Resolved adapter routing table without importing cloud SDKs when disabled."""

    tier: TierName
    cloud_enabled: bool
    script_provider: str
    diagram_provider: str
    voice_provider: str
    alignment_provider: str
    music_provider: str
    image_provider: str
    motion_provider: str
    compositor_provider: str
    thumbnail_provider: str
    qa_provider: str
    validated_models: tuple[str, ...]
    optional_cloud_adapters: tuple[str, ...] = ()


DEFAULT_FREE_LOCAL_MODELS: tuple[ModelSelection, ...] = (
    ModelSelection("script", "qwen3.5:4b", "Apache-2.0"),
    ModelSelection("voice", "Kokoro-82M-ONNX", "Apache-2.0"),
    ModelSelection("alignment", "Parakeet-TDT-0.6B", "CC-BY-4.0"),
    ModelSelection("music", "ACE-Step-1.5-2B", "MIT"),
    ModelSelection("image", "FLUX.1-schnell", "Apache-2.0"),
    ModelSelection("motion", "Depth-Anything-V2-Small", "Apache-2.0"),
)

DEFAULT_PRO_MONETIZED_MODELS: tuple[ModelSelection, ...] = (
    ModelSelection("script", "gemini-4-neon", "COMMERCIAL-API"),
    ModelSelection("voice", "gemini-3.8-flash-tts", "COMMERCIAL-API"),
    ModelSelection("alignment", "Parakeet-TDT-0.6B", "CC-BY-4.0"),
    ModelSelection("music", "lyria-4", "COMMERCIAL-API"),
    ModelSelection("image", "gemini-nano-banana-3", "COMMERCIAL-API"),
    ModelSelection("motion", "higgsfield-api", "COMMERCIAL-API"),
    ModelSelection("motion_kling", "kling-paid", "COMMERCIAL-API"),
    ModelSelection("prop_3d", "tripo-paid", "COMMERCIAL-API"),
    ModelSelection("motion_veo", "veo-3.1-lite", "COMMERCIAL-API"),
    ModelSelection("qa", "gemini-decision-2", "COMMERCIAL-API"),
)


def resolve_optional_cloud_adapters(config: AdapterConfig | None = None) -> dict[str, type[Any]]:
    """Register optional Tier 2 adapters (`kling`, `tripo3d`, `veo`) strictly when enabled.

    Enforces `VSEC-28`: when `allow_cloud_ai=False`, zero optional cloud adapters are registered
    and no cloud adapter modules are imported.
    """
    cfg = config if config is not None else AdapterConfig.from_env()
    if cfg.tier == "pro_monetized" and not cfg.allow_cloud_ai:
        raise CloudAIDisabledError(
            "VSEC-28: Optional Tier 2 cloud adapters (kling, tripo3d, veo) cannot register "
            "while VI_ALLOW_CLOUD_AI=false."
        )
    if not cfg.allow_cloud_ai:
        return {}

    from vi_automation.adapters.cloud.kling import KlingVideoAdapter
    from vi_automation.adapters.cloud.tripo3d import Tripo3DAdapter
    from vi_automation.adapters.cloud.veo import Veo31Adapter

    return {
        "kling": KlingVideoAdapter,
        "tripo3d": Tripo3DAdapter,
        "veo": Veo31Adapter,
    }


def resolve_tier_adapters(config: AdapterConfig | None = None) -> ResolvedTierSpec:
    """Resolve active tier adapters with VSEC-28 fail-closed and VSEC-39 license checks."""
    cfg = config if config is not None else AdapterConfig.from_env()

    if cfg.tier == "pro_monetized" and not cfg.allow_cloud_ai:
        raise CloudAIDisabledError(
            "VSEC-28: Tier 2 (pro_monetized) cloud adapters are disabled while "
            "VI_ALLOW_CLOUD_AI=false. Explicitly opt in via VI_ALLOW_CLOUD_AI=true."
        )

    selected_models = cfg.models or (
        DEFAULT_PRO_MONETIZED_MODELS if cfg.tier == "pro_monetized" else DEFAULT_FREE_LOCAL_MODELS
    )

    validated_ids: list[str] = []
    for entry in selected_models:
        validate_model_license(entry.model_id, entry.license_code)
        validated_ids.append(entry.model_id)

    if cfg.tier == "pro_monetized" and cfg.allow_cloud_ai:
        optional_registry = resolve_optional_cloud_adapters(cfg)
        return ResolvedTierSpec(
            tier="pro_monetized",
            cloud_enabled=True,
            script_provider="gemini-4-neon",
            diagram_provider="archify-v3.3.0",
            voice_provider="gemini-3.8-flash-tts",
            alignment_provider="parakeet-tdt-0.6b",
            music_provider="lyria-4",
            image_provider="gemini-nano-banana-3",
            motion_provider="higgsfield-api",
            compositor_provider="hyperframes-v0.10.43",
            thumbnail_provider="canva-mcp",
            qa_provider="gemini-decision-2",
            validated_models=tuple(validated_ids),
            optional_cloud_adapters=tuple(sorted(optional_registry.keys())),
        )

    return ResolvedTierSpec(
        tier="free_local",
        cloud_enabled=False,
        script_provider="antigravity-or-ollama-qwen3.5",
        diagram_provider="archify-v3.3.0",
        voice_provider="kokoro-onnx",
        alignment_provider="parakeet-tdt-0.6b",
        music_provider="ace-step-1.5-or-freepd-cc0",
        image_provider="nano-banana-or-flux-schnell",
        motion_provider="depth-anything-v2-small",
        compositor_provider="hyperframes-v0.10.43",
        thumbnail_provider="canva-mcp-or-hyperframes-still",
        qa_provider="hyperframes-check-and-ffprobe",
        validated_models=tuple(validated_ids),
        optional_cloud_adapters=(),
    )
