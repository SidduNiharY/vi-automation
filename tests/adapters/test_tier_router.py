"""Tests for VSEC-28 fail-closed dual-tier adapter router and Protocol fakes."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.fakes import (
    FakeAlignmentEngine,
    FakeAnalyticsClient,
    FakeCompositorEngine,
    FakeDiagramVideoEngine,
    FakeImageEngine,
    FakeMotionClipEngine,
    FakeMusicEngine,
    FakePublisher,
    FakeQAEvaluator,
    FakeScriptEngine,
    FakeThumbnailEngine,
    FakeVoiceEngine,
)
from vi_automation.adapters.protocols import (
    AlignmentEngine,
    AnalyticsClient,
    CompositorEngine,
    DiagramVideoEngine,
    ImageEngine,
    MotionClipEngine,
    MusicEngine,
    Publisher,
    QAEvaluator,
    ScriptEngine,
    ThumbnailEngine,
    VoiceEngine,
)
from vi_automation.adapters.router import (
    AdapterConfig,
    CloudAIDisabledError,
    ModelSelection,
    resolve_tier_adapters,
)
from vi_automation.compliance.licenses import BannedLicenseError


def test_default_config_selects_free_local_tier_and_blocks_cloud(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("VI_ALLOW_CLOUD_AI", raising=False)
    cfg = AdapterConfig.from_env(tier="free_local")
    resolved = resolve_tier_adapters(cfg)
    assert resolved.tier == "free_local"
    assert resolved.cloud_enabled is False
    assert resolved.voice_provider == "kokoro-onnx"


def test_pro_monetized_with_allow_cloud_ai_false_raises() -> None:
    cfg = AdapterConfig(tier="pro_monetized", allow_cloud_ai=False)
    with pytest.raises(CloudAIDisabledError):
        resolve_tier_adapters(cfg)


@pytest.mark.parametrize("raw_val", [None, "", "0", "1", "yes", "FALSE"])
def test_from_env_fails_closed_unless_exact_true(
    monkeypatch: pytest.MonkeyPatch, raw_val: str | None
) -> None:
    if raw_val is None:
        monkeypatch.delenv("VI_ALLOW_CLOUD_AI", raising=False)
    else:
        monkeypatch.setenv("VI_ALLOW_CLOUD_AI", raw_val)
    cfg = AdapterConfig.from_env(tier="pro_monetized")
    assert cfg.allow_cloud_ai is False
    with pytest.raises(CloudAIDisabledError):
        resolve_tier_adapters(cfg)


def test_pro_monetized_with_allow_cloud_ai_true_resolves() -> None:
    cfg = AdapterConfig(tier="pro_monetized", allow_cloud_ai=True, episode_budget_usd=1.0)
    resolved = resolve_tier_adapters(cfg)
    assert resolved.tier == "pro_monetized"
    assert resolved.cloud_enabled is True
    assert resolved.music_provider == "lyria-4"
    assert resolved.motion_provider == "higgsfield-api"


def test_tier_router_validates_models_against_vsec39() -> None:
    cfg = AdapterConfig(
        tier="free_local",
        allow_cloud_ai=False,
        models=(ModelSelection("music", "facebook/musicgen-small", "CC-BY-NC-4.0"),),
    )
    with pytest.raises(BannedLicenseError):
        resolve_tier_adapters(cfg)


def test_all_offline_fakes_implement_protocols(tmp_path: Path) -> None:
    pairs = [
        (FakeScriptEngine(), ScriptEngine),
        (FakeDiagramVideoEngine(), DiagramVideoEngine),
        (FakeVoiceEngine(), VoiceEngine),
        (FakeAlignmentEngine(), AlignmentEngine),
        (FakeMusicEngine(), MusicEngine),
        (FakeImageEngine(), ImageEngine),
        (FakeMotionClipEngine(), MotionClipEngine),
        (FakeCompositorEngine(), CompositorEngine),
        (FakeThumbnailEngine(), ThumbnailEngine),
        (FakeQAEvaluator(), QAEvaluator),
        (FakePublisher(), Publisher),
        (FakeAnalyticsClient(), AnalyticsClient),
    ]
    for fake, proto in pairs:
        assert isinstance(fake, proto), f"{fake!r} does not satisfy {proto!r}"
