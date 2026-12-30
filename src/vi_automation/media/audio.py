"""U6/U7/U12/U14 Voice blending, multi-speaker synthesis, audio-first timeline & foley bus."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Literal, Protocol, runtime_checkable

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
from vi_automation.schemas.story_spec import AssetProvenance, StoryBeat, TargetFormat

# U12 Format-aware pause trimming defaults
SHORTS_PAUSE_TRIGGER_S = 0.22
SHORTS_PAUSE_TARGET_S = 0.12
LONGFORM_PAUSE_TRIGGER_S = 0.45
LONGFORM_PAUSE_TARGET_S = 0.25

# U14 Supported commercial-safe delivery cues & micro-foley cue types
DELIVERY_CUES: frozenset[str] = frozenset(
    {
        "neutral",
        "urgent_hook",
        "curious_reveal",
        "quiet_tension",
        "skeptical_question",
        "crisp_takeaway",
    }
)

FOLEY_CUE_TYPES: frozenset[str] = frozenset({"riser", "whoosh", "ui_click", "low_hit"})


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


@runtime_checkable
class ExpressiveTTSBackend(Protocol):
    """Injectable Apache 2.0 expressive TTS backend (Fun-CosyVoice3 / Qwen3-TTS)."""

    async def synthesize_expressive(
        self,
        *,
        text: str,
        speaker_id: str,
        voice_spec: str,
        delivery_cue: str,
        speech_rate: float,
        output_wav: Path,
        reference_wav: Path | None = None,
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
    """Single commercial-cleared CC0/CC-BY procedural micro-SFX cue on the U7/U14 foley bus."""

    model_config = ConfigDict(extra="forbid")

    cue_id: str = Field(min_length=1)
    cue_type: str = Field(default="whoosh", min_length=1)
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
    """Validated U7/U14 foley bus cue sheet ducked under narration prior to -14 LUFS mastering."""

    model_config = ConfigDict(extra="forbid")

    episode_id: str = Field(min_length=1)
    cues: list[FoleyCue] = Field(default_factory=list)
    duck_under_voice_db: float = Field(default=-14.0, ge=-30.0, le=-3.0)


class BeatAudioInput(BaseModel):
    """Input pairing a beat with its trimmed WAV path, duration, and aligned transcript (U12)."""

    model_config = ConfigDict(extra="forbid")

    beat_id: str = Field(min_length=1)
    wav_path: str = Field(min_length=1)
    raw_duration_s: float = Field(gt=0.0)
    transcript: AlignedTranscript
    emphasis_words: list[str] = Field(default_factory=list)
    sfx_cue_type: str | None = None


class WordEmphasisMarker(BaseModel):
    """Exact millisecond marker for a word-locked kinetic pop / pattern interrupt (U12)."""

    model_config = ConfigDict(extra="forbid")

    beat_id: str = Field(min_length=1)
    word: str = Field(min_length=1)
    global_start_s: float = Field(ge=0.0)
    global_end_s: float = Field(ge=0.0)
    beat_relative_s: float = Field(ge=0.0)


class AudioFirstBeatTiming(BaseModel):
    """Exact beat window derived strictly from trimmed spoken audio + word timestamps (U12)."""

    model_config = ConfigDict(extra="forbid")

    beat_id: str = Field(min_length=1)
    wav_path: str = Field(min_length=1)
    start_s: float = Field(ge=0.0)
    end_s: float = Field(gt=0.0)
    duration_s: float = Field(gt=0.0)
    seconds_trimmed: float = Field(default=0.0, ge=0.0)
    words: list[WordTimestamp] = Field(default_factory=list)
    emphasis_markers: list[WordEmphasisMarker] = Field(default_factory=list)
    sfx_cue_type: str | None = None


class AudioFirstTimeline(BaseModel):
    """Complete audio-first master timeline eliminating dead air and frozen frames (U12)."""

    model_config = ConfigDict(extra="forbid")

    episode_id: str = Field(min_length=1)
    target_format: TargetFormat
    pause_profile: Literal["shorts", "long_form"]
    total_duration_s: float = Field(gt=0.0)
    total_seconds_trimmed: float = Field(default=0.0, ge=0.0)
    beats: list[AudioFirstBeatTiming] = Field(min_length=1)
    cut_times_s: list[float] = Field(default_factory=list)


class SynthesizedBeatAudio(BaseModel):
    """Metadata emitted by MultiSpeakerVoiceSynthesizer for one beat (U14)."""

    model_config = ConfigDict(extra="forbid")

    beat_id: str = Field(min_length=1)
    speaker_id: str = Field(min_length=1)
    voice_spec: str = Field(min_length=1)
    engine_id: str = Field(min_length=1)
    license_code: str = Field(min_length=1)
    delivery_cue: str = Field(default="neutral", min_length=1)
    speech_rate: float = Field(default=1.0, ge=0.80, le=1.25)
    output_wav: str = Field(min_length=1)


def format_voice_blend_spec(profile: ChannelProfile, speaker_id: str = "narrator") -> str:
    """Resolve U6/U14 signature blended channel voice or speaker override for `speaker_id`."""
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


class FunCosyVoice3Adapter:
    """U14 Apache 2.0 Fun-CosyVoice3-0.5B-2512 expressive voice adapter (offline, VSEC-19/39)."""

    model_id: str = "Fun-CosyVoice3-0.5B-2512"
    license_code: str = "Apache-2.0"

    def __init__(
        self,
        backend: ExpressiveTTSBackend,
        *,
        reference_voices: Mapping[str, Path] | None = None,
        hf_hub_offline: bool = True,
        trust_remote_code: bool = False,
    ) -> None:
        if not hf_hub_offline or trust_remote_code:
            raise ValueError(
                "VSEC-19 violation: Fun-CosyVoice3 requires hf_hub_offline=True and "
                "trust_remote_code=False"
            )
        validate_model_license(self.model_id, self.license_code)
        self._backend = backend
        self._reference_voices = dict(reference_voices or {})
        self.hf_hub_offline = hf_hub_offline
        self.trust_remote_code = trust_remote_code

    async def synthesize_beat(
        self,
        *,
        text: str,
        speaker_id: str,
        voice_spec: str,
        delivery_cue: str,
        speech_rate: float,
        output_wav: Path,
    ) -> Path:
        validate_model_license(self.model_id, self.license_code)
        output_wav.parent.mkdir(parents=True, exist_ok=True)
        return await self._backend.synthesize_expressive(
            text=text,
            speaker_id=speaker_id,
            voice_spec=voice_spec,
            delivery_cue=delivery_cue,
            speech_rate=speech_rate,
            output_wav=output_wav,
            reference_wav=self._reference_voices.get(speaker_id),
        )


class Qwen3TTSAdapter:
    """U14 Apache 2.0 Qwen3-TTS (0.6B/1.7B) expressive voice adapter (offline, VSEC-19/39)."""

    license_code: str = "Apache-2.0"

    def __init__(
        self,
        backend: ExpressiveTTSBackend,
        *,
        model_id: str = "Qwen3-TTS-0.6B",
        hf_hub_offline: bool = True,
        trust_remote_code: bool = False,
    ) -> None:
        if not hf_hub_offline or trust_remote_code:
            raise ValueError(
                "VSEC-19 violation: Qwen3-TTS requires hf_hub_offline=True and "
                "trust_remote_code=False"
            )
        validate_model_license(model_id, self.license_code)
        self.model_id = model_id
        self._backend = backend
        self.hf_hub_offline = hf_hub_offline
        self.trust_remote_code = trust_remote_code

    async def synthesize_beat(
        self,
        *,
        text: str,
        speaker_id: str,
        voice_spec: str,
        delivery_cue: str,
        speech_rate: float,
        output_wav: Path,
    ) -> Path:
        validate_model_license(self.model_id, self.license_code)
        output_wav.parent.mkdir(parents=True, exist_ok=True)
        return await self._backend.synthesize_expressive(
            text=text,
            speaker_id=speaker_id,
            voice_spec=voice_spec,
            delivery_cue=delivery_cue,
            speech_rate=speech_rate,
            output_wav=output_wav,
            reference_wav=None,
        )


class MultiSpeakerVoiceSynthesizer:
    """U14 multi-speaker router across kokoro-onnx blends & Fun-CosyVoice3 / Qwen3-TTS."""

    def __init__(
        self,
        *,
        kokoro: KokoroVoiceBlendSynthesizer,
        expressive_adapter: FunCosyVoice3Adapter | Qwen3TTSAdapter | None = None,
        expressive_cues: frozenset[str] | None = None,
    ) -> None:
        self._kokoro = kokoro
        self._expressive = expressive_adapter
        self._expressive_cues = expressive_cues or frozenset(
            {
                "urgent_hook",
                "curious_reveal",
                "quiet_tension",
                "skeptical_question",
                "crisp_takeaway",
            }
        )

    async def synthesize_beat(
        self,
        beat: StoryBeat,
        output_wav: Path,
        profile: ChannelProfile,
    ) -> SynthesizedBeatAudio:
        """Route a StoryBeat to its speaker_id voice blend or expressive Apache 2.0 adapter."""
        validate_model_license(profile.voice_blend.engine, profile.voice_blend.license_code)
        for model_id in profile.voice_blend.models:
            validate_model_license(model_id, profile.voice_blend.license_code)

        speaker_id = beat.speaker_id
        voice_spec = format_voice_blend_spec(profile, speaker_id=speaker_id)
        delivery_cue = getattr(beat, "delivery_cue", None) or "neutral"
        speech_rate = float(getattr(beat, "speech_rate", 1.0))

        use_expressive = self._expressive is not None and delivery_cue in self._expressive_cues
        if use_expressive and self._expressive is not None:
            path = await self._expressive.synthesize_beat(
                text=beat.narration_text,
                speaker_id=speaker_id,
                voice_spec=voice_spec,
                delivery_cue=delivery_cue,
                speech_rate=speech_rate,
                output_wav=output_wav,
            )
            return SynthesizedBeatAudio(
                beat_id=beat.beat_id,
                speaker_id=speaker_id,
                voice_spec=voice_spec,
                engine_id=self._expressive.model_id,
                license_code=self._expressive.license_code,
                delivery_cue=delivery_cue,
                speech_rate=speech_rate,
                output_wav=str(path),
            )

        path = await self._kokoro.synthesize(
            beat.narration_text,
            output_wav,
            profile,
            speaker_id=speaker_id,
        )
        return SynthesizedBeatAudio(
            beat_id=beat.beat_id,
            speaker_id=speaker_id,
            voice_spec=voice_spec,
            engine_id=profile.voice_blend.engine,
            license_code=profile.voice_blend.license_code,
            delivery_cue=delivery_cue,
            speech_rate=speech_rate,
            output_wav=str(path),
        )

    async def synthesize_episode(
        self,
        beats: Sequence[StoryBeat],
        output_dir: Path,
        profile: ChannelProfile,
    ) -> list[SynthesizedBeatAudio]:
        """Synthesize every beat in timeline order with speaker_id & delivery_cue routing."""
        output_dir.mkdir(parents=True, exist_ok=True)
        results: list[SynthesizedBeatAudio] = []
        for beat in sorted(beats, key=lambda b: b.order):
            wav_path = output_dir / f"{beat.beat_id}.wav"
            results.append(await self.synthesize_beat(beat, wav_path, profile))
        return results


class MicroFoleyPlanner:
    """U14 deterministic micro-foley planner mapping riser/whoosh/ui_click/low_hit to CC0 assets."""

    def __init__(self, cue_library: Mapping[str, AssetProvenance]) -> None:
        self._library: dict[str, AssetProvenance] = {}
        for cue_type, asset in cue_library.items():
            key = cue_type.strip().lower()
            if not asset.is_audio:
                raise BannedLicenseError(
                    f"MicroFoleyPlanner asset for {cue_type!r} must set is_audio=True"
                )
            validate_asset_provenance(asset)
            self._library[key] = asset

    def plan_for_timeline(
        self,
        timeline: AudioFirstTimeline,
        *,
        default_gain_db: float = -16.0,
        duck_under_voice_db: float = -14.0,
    ) -> FoleyBusPlan:
        """Build a validated FoleyBusPlan aligned to beat boundaries and explicit cue types."""
        cues: list[FoleyCue] = []
        for idx, beat in enumerate(timeline.beats):
            cue_type = (beat.sfx_cue_type or "").strip().lower()
            if not cue_type:
                if idx == 0 and "riser" in self._library:
                    cue_type = "riser"
                elif idx > 0 and "whoosh" in self._library:
                    cue_type = "whoosh"
            if cue_type and cue_type in self._library:
                cues.append(
                    FoleyCue(
                        cue_id=f"{beat.beat_id}-{cue_type}",
                        cue_type=cue_type,
                        timestamp_s=beat.start_s,
                        gain_db=default_gain_db,
                        asset=self._library[cue_type],
                    )
                )
        return FoleyBusPlan(
            episode_id=timeline.episode_id,
            cues=cues,
            duck_under_voice_db=duck_under_voice_db,
        )


def snap_cuts_to_beats(
    cut_times_s: Sequence[float],
    beat_times_s: Sequence[float],
    *,
    max_snap_window_s: float = 0.18,
) -> list[float]:
    """U7/U12: Snap scene cut timestamps to nearest musical downbeat within `max_snap_window_s`."""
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
    trigger_gap_s: float | None = None,
    target_gap_s: float | None = None,
    format_profile: Literal["shorts", "long_form"] | None = None,
) -> tuple[list[WordTimestamp], float]:
    """U7/U12: Compress dead narration pauses, supporting format-aware Shorts vs Long-Form profiles.

    Profiles:
    - `format_profile="shorts"`: `0.22s -> 0.12s` (high-energy Shorts/Reels, zero swipe-away gaps)
    - `format_profile="long_form"`: `0.45s -> 0.25s` (natural documentary breathing room)
    - Default (legacy): `0.35s -> 0.20s` when neither `format_profile` nor explicit args are passed.

    Returns `(trimmed_words, total_seconds_saved)`.
    """
    if format_profile == "shorts":
        resolved_trigger = trigger_gap_s if trigger_gap_s is not None else SHORTS_PAUSE_TRIGGER_S
        resolved_target = target_gap_s if target_gap_s is not None else SHORTS_PAUSE_TARGET_S
    elif format_profile == "long_form":
        resolved_trigger = trigger_gap_s if trigger_gap_s is not None else LONGFORM_PAUSE_TRIGGER_S
        resolved_target = target_gap_s if target_gap_s is not None else LONGFORM_PAUSE_TARGET_S
    else:
        resolved_trigger = trigger_gap_s if trigger_gap_s is not None else 0.35
        resolved_target = target_gap_s if target_gap_s is not None else 0.20

    if resolved_trigger <= resolved_target:
        raise ValueError("trigger_gap_s must be strictly greater than target_gap_s")
    if not words:
        return [], 0.0

    trimmed: list[WordTimestamp] = []
    cumulative_shift = 0.0
    prev_end_original: float | None = None

    for item in words:
        if prev_end_original is not None:
            gap = item.start_s - prev_end_original
            if gap > resolved_trigger:
                cumulative_shift += gap - resolved_target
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


class AudioFirstTimelineBuilder:
    """U12: Build exact beat start/end windows from trimmed voiceover WAVs & aligned transcripts."""

    def build(
        self,
        *,
        episode_id: str,
        target_format: TargetFormat,
        beat_inputs: Sequence[BeatAudioInput],
        music_beat_times_s: Sequence[float] = (),
        max_snap_window_s: float = 0.08,
        inter_beat_pad_s: float | None = None,
    ) -> AudioFirstTimeline:
        """Compute exact audio-driven beat timings with format-aware pause trimming & beat snap."""
        if not beat_inputs:
            raise ValueError("AudioFirstTimelineBuilder requires at least one BeatAudioInput")

        is_long = target_format == TargetFormat.YOUTUBE_LONG
        pause_profile: Literal["shorts", "long_form"] = "long_form" if is_long else "shorts"
        pad_s = inter_beat_pad_s if inter_beat_pad_s is not None else (0.18 if is_long else 0.08)

        cursor_s = 0.0
        total_trimmed = 0.0
        timed_beats: list[AudioFirstBeatTiming] = []
        raw_cuts: list[float] = []

        for idx, item in enumerate(beat_inputs):
            trimmed_words, saved_s = trim_dead_pauses(
                item.transcript.words,
                format_profile=pause_profile,
            )
            total_trimmed += saved_s

            # Derive exact speech duration from trimmed words or raw WAV minus saved silence.
            speech_end = trimmed_words[-1].end_s if trimmed_words else item.raw_duration_s
            raw_effective = min(item.raw_duration_s - saved_s, speech_end + pad_s)
            effective_dur = max(0.25, round(raw_effective, 4))
            if trimmed_words and effective_dur < speech_end:
                effective_dur = round(speech_end + pad_s, 4)

            start_s = round(cursor_s, 4)
            end_s = round(start_s + effective_dur, 4)

            # Snap internal cut boundary to musical downbeat within +-0.08s without clipping speech.
            if music_beat_times_s and idx < len(beat_inputs) - 1:
                snapped = snap_cuts_to_beats(
                    [end_s], music_beat_times_s, max_snap_window_s=max_snap_window_s
                )[0]
                if snapped >= start_s + speech_end:
                    end_s = round(snapped, 4)
                    effective_dur = round(end_s - start_s, 4)

            emphasis_set = {
                re.sub(r"[^a-z0-9-]+", "", w.lower()) for w in item.emphasis_words if w.strip()
            }
            shifted_words: list[WordTimestamp] = []
            emphasis_markers: list[WordEmphasisMarker] = []

            for w in trimmed_words:
                g_start = round(start_s + w.start_s, 4)
                g_end = round(start_s + w.end_s, 4)
                shifted_words.append(w.model_copy(update={"start_s": g_start, "end_s": g_end}))
                norm_word = re.sub(r"[^a-z0-9-]+", "", w.word.lower())
                if norm_word and norm_word in emphasis_set:
                    emphasis_markers.append(
                        WordEmphasisMarker(
                            beat_id=item.beat_id,
                            word=w.word,
                            global_start_s=g_start,
                            global_end_s=g_end,
                            beat_relative_s=round(w.start_s, 4),
                        )
                    )

            timed_beats.append(
                AudioFirstBeatTiming(
                    beat_id=item.beat_id,
                    wav_path=item.wav_path,
                    start_s=start_s,
                    end_s=end_s,
                    duration_s=effective_dur,
                    seconds_trimmed=saved_s,
                    words=shifted_words,
                    emphasis_markers=emphasis_markers,
                    sfx_cue_type=item.sfx_cue_type,
                )
            )
            cursor_s = end_s
            if idx < len(beat_inputs) - 1:
                raw_cuts.append(end_s)

        return AudioFirstTimeline(
            episode_id=episode_id,
            target_format=target_format,
            pause_profile=pause_profile,
            total_duration_s=round(cursor_s, 4),
            total_seconds_trimmed=round(total_trimmed, 4),
            beats=timed_beats,
            cut_times_s=raw_cuts,
        )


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
