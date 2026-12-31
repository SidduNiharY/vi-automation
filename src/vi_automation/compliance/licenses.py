"""VSEC-39: Commercial license, Content ID, and non-commercial weight enforcer."""

from __future__ import annotations

import re

from vi_automation.schemas.story_spec import (
    SHORTS_CLAIM_FREE_THRESHOLD_S,
    AssetProvenance,
    StorySpec,
    TargetFormat,
)


class BannedLicenseError(ValueError):
    """Raised when a model, asset, license, or source violates VSEC-39 commercial rules."""


APPROVED_LICENSE_CODES: frozenset[str] = frozenset(
    {
        "APACHE-2.0",
        "MIT",
        "BSD-2-CLAUSE",
        "BSD-3-CLAUSE",
        "ISC",
        "CC0",
        "CC0-1.0",
        "PD",
        "PDM",
        "PDM-1.0",
        "PUBLIC-DOMAIN",
        "US-GOV-PD",
        "CC-BY",
        "CC-BY-3.0",
        "CC-BY-4.0",
        "PEXELS",
        "PIXABAY-VIDEO",
        "ORIGINAL",
        "OPENRAIL++-M",
        "STABILITY-COMMUNITY",
        "LTX-2-COMMUNITY",
        "GEMMA-TERMS",
        "COMMERCIAL-API",
        "OFL-1.1",
    }
)

# Normalized substrings (lowercased, punctuation collapsed to '-') for banned models & engines.
BANNED_MODEL_PATTERNS: tuple[str, ...] = (
    "omnivoice",
    "breeze-tts-2",
    "llama-outetts",
    "drama-3-gguf",
    "sherpa-onnx-pocket-tts",
    "f5-tts",
    "edge-tts",
    "elevenlabs-free",
    "musicgen",
    "audiocraft",
    "flux-1-dev",
    "flux-dev",
    "sdxl-turbo",
    "depth-anything-v2-base",
    "depth-anything-v2-large",
    "depth-anything-v2-giant",
    "pulid",
    "insightface",
    "ip-adapter-flux",
    "ip-adapter-faceid",
    "higgsfield-free",
    "higgsfield-lite",
    "sora-2",
    # Track 4 (U19) newly discovered VSEC-39 hard blocks
    "hunyuanvideo",
    "framepack-hunyuan",
    "hallo2",
    "jixiaozhong-sonic",
    "sonic-lipsync",
    "tripo-free",
    "tripo3d-free",
    "liveportrait-insightface",
    "invideo",
    # Phase 12 (U38) newly discovered VSEC-39 non-commercial / restricted weights
    "flux-2-klein-9b",
    "flux2-klein-9b",
    "cogvideox-5b",
    "skyreels-v2",
    "qwen-image-2-1",
)

# Normalized substrings for banned data/media sources.
BANNED_SOURCE_PATTERNS: tuple[str, ...] = (
    "pixabay-audio",
    "pixabay-com-music",
    "pixabay-com-sound-effects",
    "cdn-pixabay-com-audio",
    "pixabay-music",
    "pixabay-sound-effects",
    "reddit",
    "reddit-com",
    "reddit-free",
    "redd-it",
    "pytrends",
    "gutenberg-org",
    "higgsfield-free",
    "higgsfield-lite",
    "elevenlabs-free",
    "tripo-free",
    "tripo3d-free",
    "invideo",
    "freesound-api",
    "freesound-org-apiv2",
)

# Content-ID-registered CC-BY audio libraries blocked on >58s Shorts/Reels (U38).
CONTENT_ID_CCBY_AUDIO_PATTERNS: tuple[str, ...] = (
    "incompetech",
    "kevin-macleod",
)

SHORTS_CONTENT_ID_THRESHOLD_S = 58.0

BANNED_LICENSE_SUBSTRINGS: tuple[str, ...] = (
    "cc-by-nc",
    "cc-by-sa",
    "non-commercial",
    "noncommercial",
    "gpl",
    "agpl",
    "share-alike",
    "sharealike",
    "no-deriv",
    "nd-4",
)


def _norm(value: str) -> str:
    """Normalize identifiers so separators/casing cannot bypass VSEC-39 checks."""
    return re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")


def _norm_license(code: str) -> str:
    return code.strip().upper().replace(" ", "-").replace("_", "-")


def validate_model_license(model_id: str, license_code: str) -> None:
    """Validate a model/engine ID and its declared license against VSEC-39 rules."""
    norm_id = _norm(model_id)
    for pattern in BANNED_MODEL_PATTERNS:
        if pattern in norm_id:
            raise BannedLicenseError(
                f"VSEC-39 blocked model/engine {model_id!r} (matched banned pattern {pattern!r})"
            )
    for pattern in BANNED_SOURCE_PATTERNS:
        if pattern in norm_id:
            raise BannedLicenseError(
                f"VSEC-39 blocked source {model_id!r} (matched banned pattern {pattern!r})"
            )

    norm_lic = _norm(license_code)
    for banned_lic in BANNED_LICENSE_SUBSTRINGS:
        if banned_lic in norm_lic:
            raise BannedLicenseError(
                f"VSEC-39 blocked license {license_code!r} for {model_id!r} "
                f"(matched {banned_lic!r})"
            )

    canonical_lic = _norm_license(license_code)
    if canonical_lic not in APPROVED_LICENSE_CODES:
        raise BannedLicenseError(
            f"VSEC-39 rejected unapproved license {license_code!r} for {model_id!r}"
        )


def validate_source_name(source_name: str) -> None:
    """Reject permanently banned media/story sources."""
    norm_src = _norm(source_name)
    for pattern in BANNED_SOURCE_PATTERNS:
        if pattern in norm_src:
            raise BannedLicenseError(
                f"VSEC-39 blocked source {source_name!r} (matched banned pattern {pattern!r})"
            )


def validate_asset_provenance(asset: AssetProvenance) -> str | None:
    """Validate one AssetProvenance entry; returns formatted attribution line if required."""
    validate_source_name(asset.source_name)
    if asset.source_url:
        validate_source_name(asset.source_url)
    if asset.model_id:
        validate_model_license(asset.model_id, asset.license_code)
    else:
        validate_model_license(asset.source_name, asset.license_code)

    if not asset.commercial_cleared:
        raise BannedLicenseError(
            f"VSEC-39 blocked asset {asset.asset_id!r}: commercial_cleared is False"
        )
    if asset.share_alike_required:
        raise BannedLicenseError(
            f"VSEC-39 blocked asset {asset.asset_id!r}: share_alike_required (CC BY-SA conflict)"
        )
    if asset.is_audio and not asset.content_id_claim_free:
        raise BannedLicenseError(
            f"VSEC-39 blocked audio asset {asset.asset_id!r}: not verified Content ID claim-free"
        )

    if asset.attribution_required:
        if asset.attribution_text and asset.attribution_text.strip():
            return asset.attribution_text.strip()
        return f"{asset.source_name} ({asset.license_code})"
    return None


def validate_story_spec_compliance(spec: StorySpec) -> list[str]:
    """Enforce VSEC-39 across all assets and audio rules; returns required attribution lines."""
    attributions: list[str] = []
    for asset in spec.provenance.media_assets:
        line = validate_asset_provenance(asset)
        if line and line not in attributions:
            attributions.append(line)

    is_long_form = TargetFormat.YOUTUBE_LONG in spec.target_formats
    if (
        not is_long_form
        and spec.total_duration_s > SHORTS_CLAIM_FREE_THRESHOLD_S
        and not spec.provenance.all_audio_claim_free
    ):
        raise BannedLicenseError(
            f"VSEC-39 blocked Short {spec.episode_id!r}: duration {spec.total_duration_s:.1f}s "
            "> 60s requires 100% claim-free audio"
        )

    for asset in spec.provenance.media_assets:
        if (
            asset.is_audio
            and not is_long_form
            and spec.total_duration_s > SHORTS_CLAIM_FREE_THRESHOLD_S
            and not asset.content_id_claim_free
        ):
            raise BannedLicenseError(
                f"VSEC-39 blocked audio {asset.asset_id!r} on >60s Short {spec.episode_id!r}"
            )
        if (
            asset.is_audio
            and not is_long_form
            and spec.total_duration_s > SHORTS_CONTENT_ID_THRESHOLD_S
        ):
            haystack = _norm(
                f"{asset.source_name} {asset.source_url or ''} {asset.attribution_text or ''}"
            )
            for pattern in CONTENT_ID_CCBY_AUDIO_PATTERNS:
                if pattern in haystack:
                    raise BannedLicenseError(
                        f"VSEC-39/U38 blocked Content-ID-registered CC-BY audio "
                        f"{asset.asset_id!r} (matched {pattern!r}) on >58s Short "
                        f"{spec.episode_id!r}; use ACE-Step 1.5 (MIT) or FreePD (CC0)"
                    )

    return attributions
