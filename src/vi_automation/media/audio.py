"""U6/U7 Voice blending, word alignment, beat-sync cuts, pause trimming, foley bus & BGM guard."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, model_validator

from vi_automation.compliance.licenses import (
    BANNED_LICENSE_SUBSTRINGS,
    BANNED_MODEL_PATTERNS,
    BANNED_SOURCE_PATTERNS,
    BannedLicenseError,
    validate_asset_provenance,
    validate_model_license,
    validate_source_name,
)
from vi_automation.schemas.profile import ChannelProfile
from vi_automation.schemas.story_spec import AssetProvenance


@runtime_checkable
class KokoroBackend(Protocol):
    """Injectable local Kokoro-82M ONNX synthesizer backend (offline, Apache 2.0)."""

    async def synthesize_blend(
        self,
        *,
        text: str,
        voice_spec: str,
        output_wav: Path,
        sample_rate: int = 24000,
    ) -> Path: ...


class WordTimestamp(BaseModel):
    """Word-level timing emitted by Parakeet TDT 0.6B (CC-BY-4.0) or faster-whisper (MIT)."""

    model_config = ConfigDict(extra="forbid")

    word: str = Field(min_length=1)
    start_s: float = Field(ge=0.0)
    end_s: float = Field(ge=0.0)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    speaker_id: str = Field(default="narrator", min_length=1)

    @model_validator(mode="after")
    def _validate_order(self) -> WordTimestamp:
        if self.end_s < self.start_s:
            raise ValueError(f"Word {self.word!r}: end_s ({self.end_s}) < start_s ({self.start_s})")
        return self


class AlignedTranscript(BaseModel):
    """Word-aligned transcript emitted by a commercial-cleared alignment engine."""

    model_config = ConfigDict(extra="forbid")

    engine_id: str = Field(default="parakeet-tdt-0.6b", min_length=1)
    license_code: str = Field(default="CC-BY-4.0", min_length=1)
    words: list[WordTimestamp] = Field(default_factory=list)
    total_duration_s: float = Field(default=0.0, ge=0.0)

    @model_validator(mode="after")
    def _validate_license(self) -> AlignedTranscript:
        validate_model_license(self.engine_id, self.license_code)
        return self


class FoleyCue(BaseModel):
    """Single commercial-cleared CC0/CC-BY procedural micro-SFX cue on the U7 foley bus."""

    model_config = ConfigDict(extra="forbid")

    cue_id: str = Field(min_length=1)
    timestamp_s: float = Field(ge=0.0)
    gain_db: float = Field(default=-16.0, ge=-48.0, le=0.0)
    asset: AssetProvenance

    @model_validator(mode="after")
    def _validate_sfx_asset(self) -> FoleyCue:
        if not self.asset.is_audio:
            raise BannedLicenseError(f"FoleyCue {self.cue_id!r} asset must set is_audio=True")
        validate_asset_provenance(self.asset)
        return self


class FoleyBusPlan(BaseModel):
    """Validated U7 foley bus cue sheet ducked under narration prior to -14 LUFS mastering."""

    model_config = ConfigDict(extra="forbid")

    episode_id: str = Field(min_length=1)
    cues: list[FoleyCue] = Field(default_factory=list)
    duck_under_voice_db: float = Field(default=-14.0, ge=-30.0, le=-3.0)


def format_voice_blend_spec(profile: ChannelProfile, speaker_id: str = "narrator") -> str:
    """Resolve U6 signature blended channel voice or speaker override for `speaker_id`."""
    if speaker_id in profile.voice_blend.speaker_map:
        return profile.voice_blend.speaker_map[speaker_id]
    parts = [f"{c.voice_id}:{c.weight:.2f}" for c in profile.voice_blend.components]
    return "blend:" + "+".join(parts)


class KokoroVoiceBlendSynthesizer:
    """U6 commercial-safe Kokoro-82M voice-blending synthesizer implementing VoiceEngine."""

    def __init__(
        self,
        backend: KokoroBackend,
        *,
        hf_hub_offline: bool = True,
        trust_remote_code: bool = False,
    ) -> None:
        if not hf_hub_offline or trust_remote_code:
            raise ValueError(
                "VSEC-19 violation: local TTS requires hf_hub_offline=True and "
                "trust_remote_code=False"
            )
        self._backend = backend
        self.hf_hub_offline = hf_hub_offline
        self.trust_remote_code = trust_remote_code

    async def synthesize(
        self,
        text: str,
        output_wav: Path,
        profile: ChannelProfile,
        speaker_id: str = "narrator",
    ) -> Path:
        """Validate profile voice blend licenses via VSEC-39 and synthesize WAV narration."""
        validate_model_license(profile.voice_blend.engine, profile.voice_blend.license_code)
        for model_id in profile.voice_blend.models:
            validate_model_license(model_id, profile.voice_blend.license_code)

        voice_spec = format_voice_blend_spec(profile, speaker_id=speaker_id)
        output_wav.parent.mkdir(parents=True, exist_ok=True)
        return await self._backend.synthesize_blend(
            text=text,
            voice_spec=voice_spec,
            output_wav=output_wav,
        )


def snap_cuts_to_beats(
    cut_times_s: Sequence[float],
    beat_times_s: Sequence[float],
    *,
    max_snap_window_s: float = 0.18,
) -> list[float]:
    """U7: Snap scene cut timestamps to the nearest musical downbeat within `max_snap_window_s`."""
    if not beat_times_s:
        return [round(t, 4) for t in cut_times_s]
    sorted_beats = sorted(beat_times_s)
    snapped: list[float] = []
    for cut in cut_times_s:
        nearest = min(sorted_beats, key=lambda b: abs(b - cut))
        if abs(nearest - cut) <= max_snap_window_s:
            snapped.append(round(nearest, 4))
        else:
            snapped.append(round(cut, 4))
    return snapped


def trim_dead_pauses(
    words: Sequence[WordTimestamp],
    *,
    trigger_gap_s: float = 0.35,
    target_gap_s: float = 0.20,
) -> tuple[list[WordTimestamp], float]:
    """U7: Compress dead narration pauses > 0.35s down to 0.20s, shifting subsequent timestamps.

    Returns `(trimmed_words, total_seconds_saved)`.
    """
    if trigger_gap_s <= target_gap_s:
        raise ValueError("trigger_gap_s must be strictly greater than target_gap_s")
    if not words:
        return [], 0.0

    trimmed: list[WordTimestamp] = []
    cumulative_shift = 0.0
    prev_end_original: float | None = None

    for item in words:
        if prev_end_original is not None:
            gap = item.start_s - prev_end_original
            if gap > trigger_gap_s:
                cumulative_shift += gap - target_gap_s
        new_start = round(max(0.0, item.start_s - cumulative_shift), 4)
        new_end = round(max(new_start, item.end_s - cumulative_shift), 4)
        trimmed.append(
            item.model_copy(
                update={
                    "start_s": new_start,
                    "end_s": new_end,
                }
            )
        )
        prev_end_original = item.end_s

    return trimmed, round(cumulative_shift, 4)


def _iter_strings(obj: Any) -> list[str]:
    """Recursively collect every string value inside a JSON-like structure."""
    found: list[str] = []
    if isinstance(obj, str):
        found.append(obj)
    elif isinstance(obj, dict):
        for val in obj.values():
            found.extend(_iter_strings(val))
    elif isinstance(obj, (list, tuple)):
        for item in obj:
            found.extend(_iter_strings(item))
    return found


def enforce_hyperframes_bgm_override(
    audio_request: dict[str, Any],
    *,
    allow_cloud_ai: bool = False,
) -> dict[str, Any]:
    """VSEC-39: Explicitly block HyperFrames' unauthenticated non-commercial BGM fallback.

    In Tier 1 (`allow_cloud_ai=False`), `audio_request["bgm"]["mode"]` MUST be `"none"` so
    HyperFrames never invokes its unauthenticated non-commercial BGM generator fallback;
    supply pre-generated MIT ACE-Step 1.5, CC0 FreePD, or procedural WAV BGM instead.
    In Tier 2 (`allow_cloud_ai=True`), only `lyria-4` is permitted as an automated BGM provider.
    """
    if not isinstance(audio_request, dict):
        raise ValueError("audio_request must be a JSON object")

    # Recursively scan every string value and full serialized payload against VSEC-39 bans.
    serialized_lower = json.dumps(audio_request).lower()
    validate_source_name(serialized_lower)
    all_values = [serialized_lower, *_iter_strings(audio_request)]
    for raw_val in all_values:
        norm_val = re.sub(r"[^a-z0-9]+", "-", raw_val.strip().lower()).strip("-")
        for pattern in BANNED_MODEL_PATTERNS:
            if pattern in norm_val:
                raise BannedLicenseError(
                    f"VSEC-39 blocked audio_request referencing banned model pattern {pattern!r}"
                )
        for pattern in BANNED_SOURCE_PATTERNS:
            if pattern in norm_val:
                raise BannedLicenseError(
                    f"VSEC-39 blocked audio_request referencing banned source pattern {pattern!r}"
                )
        for pattern in BANNED_LICENSE_SUBSTRINGS:
            if pattern in norm_val:
                raise BannedLicenseError(
                    f"VSEC-39 blocked audio_request referencing banned license pattern {pattern!r}"
                )

    for key in ("model", "model_id", "engine", "voice_model", "bgm_model"):
        val = audio_request.get(key)
        if isinstance(val, str) and val.strip():
            lic = str(audio_request.get("license_code") or "Apache-2.0")
            validate_model_license(val, lic)

    bgm = audio_request.get("bgm")
    if not isinstance(bgm, dict):
        raise BannedLicenseError(
            "VSEC-39 blocked audio_request: missing explicit bgm={'mode': 'none'} override "
            "(required to disable HyperFrames unauthenticated non-commercial BGM fallback)."
        )

    bgm_model = bgm.get("model") or bgm.get("model_id")
    if isinstance(bgm_model, str) and bgm_model.strip():
        validate_model_license(bgm_model, str(bgm.get("license_code") or "MIT"))

    mode = str(bgm.get("mode") or "").strip().lower()
    provider = str(bgm.get("provider") or "").strip().lower()
    if mode != "none" and (not allow_cloud_ai or provider != "lyria-4"):
        raise BannedLicenseError(
            "VSEC-39 blocked HyperFrames unauthenticated BGM fallback: set "
            "bgm={'mode': 'none'} in Tier 1 (use local MIT ACE-Step 1.5 / CC0 FreePD WAV), "
            "or enable Tier 2 with provider='lyria-4'."
        )

    if str(audio_request.get("provider") or "").strip().lower() == "gemini" and not allow_cloud_ai:
        raise BannedLicenseError(
            "VSEC-28 blocked cloud provider 'gemini' while VI_ALLOW_CLOUD_AI=false."
        )

    return audio_request
