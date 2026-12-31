"""Tests for Phase 8 opt-in Tier 2 Cloud AI adapters, Higgsfield, ElevenLabs, and USD budget cap."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.fakes import make_sample_story_spec
from vi_automation.adapters.cloud import (
    BudgetExceededError,
    ElevenLabsTTSAdapter,
    EpisodeBudgetLedger,
    GeminiDecision2QAAdapter,
    GeminiFlashTTSVoiceAdapter,
    GeminiLyria4MusicAdapter,
    GeminiNanoBanana3ImageAdapter,
    GeminiNeonScriptAdapter,
    GeminiOmniFlashMotionAdapter,
    HiggsfieldMotionClipAdapter,
    KlingVideoAdapter,
    Tripo3DAdapter,
    Veo31Adapter,
)
from vi_automation.adapters.router import (
    AdapterConfig,
    CloudAIDisabledError,
    resolve_optional_cloud_adapters,
    resolve_tier_adapters,
)
from vi_automation.compliance.licenses import BannedLicenseError
from vi_automation.schemas.profile import load_channel_profile


class RecordingCloudTransport:
    def __init__(self, response_map: dict[str, Any] | None = None) -> None:
        self.calls: list[tuple[str, dict[str, str], dict[str, Any]]] = []
        self.response_map = response_map or {}

    async def post_json(
        self,
        url: str,
        *,
        headers: dict[str, str],
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        self.calls.append((url, dict(headers), dict(payload)))
        return dict(self.response_map)


def test_all_cloud_adapters_fail_closed_when_allow_cloud_ai_is_false(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("VI_ALLOW_CLOUD_AI", "false")
    transport = RecordingCloudTransport()
    ledger = EpisodeBudgetLedger(max_episode_usd=2.0)

    for factory in [
        lambda: GeminiNeonScriptAdapter(
            api_key="gem-key-12345678", transport=transport, budget_ledger=ledger
        ),
        lambda: GeminiFlashTTSVoiceAdapter(
            api_key="gem-key-12345678", transport=transport, budget_ledger=ledger
        ),
        lambda: GeminiLyria4MusicAdapter(
            api_key="gem-key-12345678", transport=transport, budget_ledger=ledger
        ),
        lambda: GeminiNanoBanana3ImageAdapter(
            api_key="gem-key-12345678", transport=transport, budget_ledger=ledger
        ),
        lambda: GeminiOmniFlashMotionAdapter(
            api_key="gem-key-12345678", transport=transport, budget_ledger=ledger
        ),
        lambda: GeminiDecision2QAAdapter(
            api_key="gem-key-12345678", transport=transport, budget_ledger=ledger
        ),
        lambda: HiggsfieldMotionClipAdapter(
            api_key="hf-key-12345678", transport=transport, budget_ledger=ledger
        ),
        lambda: ElevenLabsTTSAdapter(
            api_key="xi-key-12345678", transport=transport, budget_ledger=ledger
        ),
        lambda: KlingVideoAdapter(
            api_key="kling-key-12345678", transport=transport, budget_ledger=ledger
        ),
        lambda: Tripo3DAdapter(
            api_key="tripo-key-12345678", transport=transport, budget_ledger=ledger
        ),
        lambda: Veo31Adapter(api_key="veo-key-12345678", transport=transport, budget_ledger=ledger),
    ]:
        with pytest.raises(CloudAIDisabledError, match="VSEC-28"):
            factory()

    # Router registers zero optional cloud adapters when VI_ALLOW_CLOUD_AI=false
    free_resolved = resolve_tier_adapters(AdapterConfig.from_env(tier="free_local"))
    assert free_resolved.optional_cloud_adapters == ()
    assert (
        resolve_optional_cloud_adapters(AdapterConfig(tier="free_local", allow_cloud_ai=False))
        == {}
    )
    with pytest.raises(CloudAIDisabledError, match="VSEC-28"):
        resolve_optional_cloud_adapters(AdapterConfig(tier="pro_monetized", allow_cloud_ai=False))

    assert len(transport.calls) == 0


async def test_higgsfield_api_payload_free_lite_block_vault_privacy_and_synthetic_flag(
    tmp_path: Path,
) -> None:
    transport = RecordingCloudTransport({"job_id": "hf-9001"})
    ledger = EpisodeBudgetLedger(max_episode_usd=2.0)

    # Permanently block Higgsfield Free and Lite web tiers (VSEC-39)
    for bad_tier in ("free", "lite", "web_free", "higgsfield-lite"):
        with pytest.raises(BannedLicenseError, match="VSEC-39"):
            HiggsfieldMotionClipAdapter(
                api_key="hf-dev-key-12345678",
                transport=transport,
                budget_ledger=ledger,
                allow_cloud_ai=True,
                billing_tier=bad_tier,
            )

    adapter = HiggsfieldMotionClipAdapter(
        api_key="hf-dev-key-12345678",
        transport=transport,
        budget_ledger=ledger,
        allow_cloud_ai=True,
        billing_tier="developer_payg_usd",
        provider_slug="kling",
        model_version="v2-master",
        rate_per_second_usd=0.08,
    )

    # Block private TechRadarBrain personal vault leakage (04 §B.1 privacy rule)
    with pytest.raises(PermissionError, match="TechRadarBrain"):
        await adapter.render_hero_clip(
            prompt="Visualize private note from techradar-vault://journal/2026.md",
            output_mp4=tmp_path / "blocked.mp4",
            episode_id="ep-hf-01",
        )
    assert len(transport.calls) == 0

    # Valid Developer API call targets https://api.higgsfield.ai with Authorization: Key <key>
    out_mp4 = tmp_path / "hero.mp4"
    res = await adapter.render_hero_clip(
        prompt="Orbital tether counterweight drifting above twilight terminator, 35mm anamorphic",
        output_mp4=out_mp4,
        duration_s=5.0,
        episode_id="ep-hf-01",
    )
    assert out_mp4.exists()
    assert res.contains_synthetic_media is True
    assert res.youtube_contains_synthetic_media is True
    assert res.instagram_is_ai_generated is True
    assert res.cost_usd == pytest.approx(0.40)

    url, headers, payload = transport.calls[0]
    assert url == "https://api.higgsfield.ai/kling/v2-master/text-to-video"
    assert headers["Authorization"] == "Key hf-dev-key-12345678"
    assert payload["duration"] == 5.0


async def test_elevenlabs_free_tier_blocked_and_gemini_adapters_respect_episode_budget_cap(
    tmp_path: Path,
) -> None:
    profile = load_channel_profile(Path("config/profiles/tech_ai_explainers.yaml"))
    sample_spec = make_sample_story_spec(episode_id="ep-budget-01")
    transport = RecordingCloudTransport(
        {
            "story_spec": sample_spec.model_dump(mode="json"),
            "passed": True,
            "synthetic_realism_score": 0.72,
        }
    )
    ledger = EpisodeBudgetLedger(max_episode_usd=0.75)

    # ElevenLabs Free tier is permanently blocked (VSEC-39)
    with pytest.raises(BannedLicenseError, match="ElevenLabs"):
        ElevenLabsTTSAdapter(
            api_key="xi-key-12345678",
            transport=transport,
            budget_ledger=ledger,
            plan_tier="free",
            allow_cloud_ai=True,
        )

    # Starter+ succeeds
    eleven = ElevenLabsTTSAdapter(
        api_key="xi-key-12345678",
        transport=transport,
        budget_ledger=ledger,
        plan_tier="starter",
        allow_cloud_ai=True,
    )
    await eleven.synthesize(
        "Short narration line.",
        tmp_path / "xi.wav",
        profile,
        episode_id="ep-budget-01",
    )

    # Exercise Gemini Tier 2 suite within the $0.75 episode budget cap
    neon = GeminiNeonScriptAdapter(
        api_key="gem-key-12345678",
        transport=transport,
        budget_ledger=ledger,
        allow_cloud_ai=True,
    )
    drafted = await neon.draft_story_spec(
        "Zero-trust AI sandboxes",
        profile,
        ["Docker network_mode: none spec"],
        episode_id="ep-budget-01",
    )
    assert drafted.episode_id == "ep-budget-01"

    tts = GeminiFlashTTSVoiceAdapter(
        api_key="gem-key-12345678",
        transport=transport,
        budget_ledger=ledger,
        allow_cloud_ai=True,
    )
    await tts.synthesize("Hello Tier 2", tmp_path / "gem.wav", profile, episode_id="ep-budget-01")

    lyria = GeminiLyria4MusicAdapter(
        api_key="gem-key-12345678",
        transport=transport,
        budget_ledger=ledger,
        allow_cloud_ai=True,
    )
    await lyria.generate_bgm(
        "Editorial pulse", 45.0, tmp_path / "lyria.wav", episode_id="ep-budget-01"
    )

    nb3 = GeminiNanoBanana3ImageAdapter(
        api_key="gem-key-12345678",
        transport=transport,
        budget_ledger=ledger,
        allow_cloud_ai=True,
    )
    await nb3.generate_image(
        "Isometric GPU die cutout",
        tmp_path / "nb3.png",
        transparent_rgba=True,
        episode_id="ep-budget-01",
    )

    omni = GeminiOmniFlashMotionAdapter(
        api_key="gem-key-12345678",
        transport=transport,
        budget_ledger=ledger,
        allow_cloud_ai=True,
    )
    motion_mp4 = await omni.generate_motion_clip(
        "3s server rack dolly shot",
        tmp_path / "omni.mp4",
        duration_s=3.0,
        episode_id="ep-budget-01",
    )

    decision = GeminiDecision2QAAdapter(
        api_key="gem-key-12345678",
        transport=transport,
        budget_ledger=ledger,
        allow_cloud_ai=True,
    )
    qa_report = await decision.evaluate(sample_spec, motion_mp4)
    assert qa_report.disclosure_required is True

    calls_before_cap = len(transport.calls)
    # Requesting another 5s clip ($0.52) exceeds remaining budget and hard-stops BEFORE HTTP call.
    with pytest.raises(BudgetExceededError, match="budget cap exceeded"):
        await omni.generate_motion_clip(
            "Another expensive hero shot",
            tmp_path / "omni2.mp4",
            duration_s=5.0,
            episode_id="ep-budget-01",
        )
    assert len(transport.calls) == calls_before_cap


async def test_phase10_kling_tripo3d_veo31_router_licenses_disclosure_and_budget(
    tmp_path: Path,
) -> None:
    # Router registers kling, tripo3d, veo strictly inside allow_cloud_ai=True
    pro_cfg = AdapterConfig(tier="pro_monetized", allow_cloud_ai=True, episode_budget_usd=1.25)
    resolved = resolve_tier_adapters(pro_cfg)
    assert resolved.optional_cloud_adapters == ("kling", "tripo3d", "veo")
    registry = resolve_optional_cloud_adapters(pro_cfg)
    assert registry == {
        "kling": KlingVideoAdapter,
        "tripo3d": Tripo3DAdapter,
        "veo": Veo31Adapter,
    }

    transport = RecordingCloudTransport({"task_id": "t-100", "operation_id": "op-200"})
    ledger = EpisodeBudgetLedger(max_episode_usd=1.00)

    # Tripo 3D Free tier MUST raise BannedLicenseError (VSEC-39)
    for bad_tier in ("free", "tripo-free", "tripo3d-free", "trial", "hobby"):
        with pytest.raises(BannedLicenseError, match="VSEC-39"):
            Tripo3DAdapter(
                api_key="tripo-key-12345678",
                transport=transport,
                budget_ledger=ledger,
                allow_cloud_ai=True,
                billing_tier=bad_tier,
            )

    # Kling Free tier blocked too
    with pytest.raises(BannedLicenseError, match="VSEC-39"):
        KlingVideoAdapter(
            api_key="kling-key-12345678",
            transport=transport,
            budget_ledger=ledger,
            allow_cloud_ai=True,
            billing_tier="free",
        )

    # Valid Kling 4.0 hero clip ($0.50) enforces synthetic disclosure + vault privacy guard
    kling = KlingVideoAdapter(
        api_key="kling-key-12345678",
        transport=transport,
        budget_ledger=ledger,
        allow_cloud_ai=True,
        model_id="kling-v4.5",
        rate_per_second_usd=0.10,
    )
    with pytest.raises(PermissionError, match="TechRadarBrain"):
        await kling.render_hero_clip(
            prompt="Read techradar-vault://private/secret.md",
            output_mp4=tmp_path / "blocked.mp4",
            episode_id="ep-p10-01",
        )

    kling_res = await kling.render_hero_clip(
        prompt="Clean kinetic server room dolly shot",
        output_mp4=tmp_path / "kling.mp4",
        duration_s=5.0,
        element_ids=["elem-chip-01"],
        episode_id="ep-p10-01",
    )
    assert kling_res.output_mp4.exists()
    assert kling_res.contains_synthetic_media is True
    assert kling_res.youtube_contains_synthetic_media is True
    assert kling_res.instagram_is_ai_generated is True
    assert kling_res.cost_usd == pytest.approx(0.50)
    assert transport.calls[-1][0] == "https://api.klingai.com/v1/videos/text2video"

    # Valid Tripo 3D Paid API `.glb` ($0.20)
    tripo = Tripo3DAdapter(
        api_key="tripo-key-12345678",
        transport=transport,
        budget_ledger=ledger,
        allow_cloud_ai=True,
        billing_tier="paid_api",
        cost_per_glb_usd=0.20,
    )
    tripo_res = await tripo.generate_glb(
        prompt="Isometric silicon microchip die with gold traces",
        output_glb=tmp_path / "chip.glb",
        episode_id="ep-p10-01",
    )
    assert tripo_res.output_glb.exists()
    assert tripo_res.commercial_cleared is True
    assert tripo_res.reusable_asset_kind == "glb_3d"
    assert len(tripo_res.sha256) == 64
    assert transport.calls[-1][0] == "https://api.tripo3d.ai/v2/openapi/task"

    # Valid Veo 3.1 Lite hero shot ($0.25 -> cumulative $0.95 <= $1.00)
    veo = Veo31Adapter(
        api_key="veo-key-12345678",
        transport=transport,
        budget_ledger=ledger,
        allow_cloud_ai=True,
        model_id="veo-3.1-lite",
    )
    veo_res = await veo.render_hero_clip(
        prompt="Slow orbital camera around optical fiber junction",
        output_mp4=tmp_path / "veo.mp4",
        duration_s=5.0,
        episode_id="ep-p10-01",
    )
    assert veo_res.output_mp4.exists()
    assert veo_res.contains_synthetic_media is True
    assert veo_res.cost_usd == pytest.approx(0.25)
    assert transport.calls[-1][0].endswith("/models/veo-3.1-lite:generateVideo")

    # Exceeding $1.00 episode budget cap raises BudgetExceededError BEFORE HTTP call
    calls_before = len(transport.calls)
    with pytest.raises(BudgetExceededError, match="budget cap exceeded"):
        await veo.render_hero_clip(
            prompt="One more clip pushing over cap",
            output_mp4=tmp_path / "veo2.mp4",
            duration_s=3.0,
            episode_id="ep-p10-01",
        )
    assert len(transport.calls) == calls_before
