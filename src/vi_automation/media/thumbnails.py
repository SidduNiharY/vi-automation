"""U9 Keyframe sharpness/contrast scorer + Canva 3-variant A/B pack + U10 IG Carousel packager."""

from __future__ import annotations

import math
from collections.abc import Sequence
from enum import StrEnum
from pathlib import Path

from PIL import Image, ImageFilter, ImageStat
from pydantic import BaseModel, ConfigDict, Field

MAX_YOUTUBE_THUMBNAIL_BYTES = 2_000_000


class ThumbnailVariantKind(StrEnum):
    """U9 three distinct thumbnail archetypes for YouTube Test & Compare."""

    CURIOSITY_GAP = "curiosity_gap"
    BOLD_STAT_DIAGRAM = "bold_stat_diagram"
    DRAMATIC_CONTRAST = "dramatic_contrast"


class KeyframeScore(BaseModel):
    """Sharpness, contrast, and exposure quality score for an extracted MP4 keyframe."""

    model_config = ConfigDict(extra="forbid")

    frame_path: str = Field(min_length=1)
    sharpness: float = Field(ge=0.0)
    contrast: float = Field(ge=0.0)
    mean_luminance: float = Field(ge=0.0, le=255.0)
    composite_score: float = Field(ge=0.0)


class ThumbnailVariantSpec(BaseModel):
    """Single Canva MCP (`canva-thumbnail-maker`) thumbnail variant specification."""

    model_config = ConfigDict(extra="forbid")

    variant_id: str = Field(min_length=1)
    kind: ThumbnailVariantKind
    keyframe_path: str = Field(min_length=1)
    headline: str = Field(min_length=1, max_length=60)
    sub_badge: str = Field(default="", max_length=40)
    width: int = Field(default=1280, gt=0)
    height: int = Field(default=720, gt=0)
    max_file_bytes: int = Field(default=MAX_YOUTUBE_THUMBNAIL_BYTES, le=MAX_YOUTUBE_THUMBNAIL_BYTES)
    canva_skill: str = Field(default="canva-thumbnail-maker")


class ThumbnailABPack(BaseModel):
    """U9 3-variant YouTube Test & Compare thumbnail package."""

    model_config = ConfigDict(extra="forbid")

    episode_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    variants: list[ThumbnailVariantSpec] = Field(min_length=3, max_length=3)


class InstagramCarouselSlide(BaseModel):
    """Single 4:5 (1080x1350) slide for a companion U10 Instagram Carousel."""

    model_config = ConfigDict(extra="forbid")

    slide_index: int = Field(ge=0)
    role: str = Field(min_length=1)
    headline: str = Field(min_length=1, max_length=120)
    body_text: str = Field(default="", max_length=400)
    visual_asset_path: str | None = None
    width: int = Field(default=1080, gt=0)
    height: int = Field(default=1350, gt=0)


class InstagramCarouselPack(BaseModel):
    """U10 companion Instagram Carousel spec (`canva-instagram-post`) with VSEC-39 credits."""

    model_config = ConfigDict(extra="forbid")

    episode_id: str = Field(min_length=1)
    caption: str = Field(min_length=1)
    canva_skill: str = Field(default="canva-instagram-post")
    slides: list[InstagramCarouselSlide] = Field(min_length=3, max_length=10)
    attributions: list[str] = Field(default_factory=list)


def score_frame_image(image_or_path: Image.Image | Path) -> KeyframeScore:
    """Compute Pillow edge-variance sharpness + RMS contrast + midtone exposure balance."""
    if isinstance(image_or_path, Path):
        frame_label = str(image_or_path)
        with Image.open(image_or_path) as loaded:
            gray = loaded.convert("L")
    else:
        frame_label = "<in-memory>"
        gray = image_or_path.convert("L")

    edges = gray.filter(ImageFilter.FIND_EDGES)
    edge_stat = ImageStat.Stat(edges)
    gray_stat = ImageStat.Stat(gray)

    sharpness = float(edge_stat.var[0])
    contrast = float(gray_stat.stddev[0])
    mean_lum = float(gray_stat.mean[0])

    # Penalize heavily under- or over-exposed frames (<35 or >220 average luminance).
    exposure_penalty = max(0.25, 1.0 - abs(mean_lum - 127.5) / 160.0)
    composite = round((math.sqrt(max(0.0, sharpness)) * 0.6 + contrast * 0.4) * exposure_penalty, 4)

    return KeyframeScore(
        frame_path=frame_label,
        sharpness=round(sharpness, 4),
        contrast=round(contrast, 4),
        mean_luminance=round(mean_lum, 4),
        composite_score=composite,
    )


def select_top_keyframes(frame_paths: Sequence[Path], *, top_k: int = 3) -> list[KeyframeScore]:
    """Score extracted MP4 keyframes and return the highest-ranked `top_k` candidates."""
    if top_k < 1:
        raise ValueError("top_k must be >= 1")
    scored = [score_frame_image(path) for path in frame_paths]
    scored.sort(key=lambda s: s.composite_score, reverse=True)
    return scored[:top_k]


def build_thumbnail_ab_pack(
    *,
    episode_id: str,
    title: str,
    keyframes: Sequence[KeyframeScore],
    key_stat_badge: str = "100% VERIFIED",
    is_vertical: bool = False,
) -> ThumbnailABPack:
    """U9: Generate 3 distinct Canva MCP thumbnail variant specs over top real keyframes."""
    if not keyframes:
        raise ValueError("At least 1 scored keyframe is required to build a ThumbnailABPack")

    width, height = (1080, 1920) if is_vertical else (1280, 720)
    short_title = title.strip()[:48]
    chosen = [keyframes[i % len(keyframes)] for i in range(3)]

    variants = [
        ThumbnailVariantSpec(
            variant_id=f"{episode_id}-thumb-a",
            kind=ThumbnailVariantKind.CURIOSITY_GAP,
            keyframe_path=chosen[0].frame_path,
            headline=f"WHY THIS WORKS: {short_title[:36]}",
            sub_badge="THE HIDDEN FLAW",
            width=width,
            height=height,
        ),
        ThumbnailVariantSpec(
            variant_id=f"{episode_id}-thumb-b",
            kind=ThumbnailVariantKind.BOLD_STAT_DIAGRAM,
            keyframe_path=chosen[1].frame_path,
            headline=short_title[:48],
            sub_badge=key_stat_badge[:40],
            width=width,
            height=height,
        ),
        ThumbnailVariantSpec(
            variant_id=f"{episode_id}-thumb-c",
            kind=ThumbnailVariantKind.DRAMATIC_CONTRAST,
            keyframe_path=chosen[2].frame_path,
            headline=f"BROKEN VS FIXED: {short_title[:34]}",
            sub_badge="BREAKDOWN",
            width=width,
            height=height,
        ),
    ]
    return ThumbnailABPack(episode_id=episode_id, title=title, variants=variants)


def build_instagram_carousel_pack(
    *,
    episode_id: str,
    title: str,
    key_takeaways: Sequence[str],
    archify_still_svgs: Sequence[Path] = (),
    keyframe_paths: Sequence[Path] = (),
    attributions: Sequence[str] = (),
) -> InstagramCarouselPack:
    """U10: Package a companion 4:5 Instagram Carousel from Archify stills + real keyframes."""
    if not key_takeaways:
        raise ValueError("InstagramCarouselPack requires at least 1 key takeaway")

    slides: list[InstagramCarouselSlide] = [
        InstagramCarouselSlide(
            slide_index=0,
            role="cover",
            headline=title[:120],
            body_text="Swipe for the full visual breakdown ->",
            visual_asset_path=str(keyframe_paths[0]) if keyframe_paths else None,
        )
    ]

    visuals: list[str] = [str(p) for p in archify_still_svgs] + [str(p) for p in keyframe_paths[1:]]
    for idx, point in enumerate(key_takeaways[:7], start=1):
        asset_ref = visuals[(idx - 1) % len(visuals)] if visuals else None
        slides.append(
            InstagramCarouselSlide(
                slide_index=idx,
                role="diagram_takeaway" if idx <= len(archify_still_svgs) else "takeaway",
                headline=f"Step {idx}",
                body_text=point[:400],
                visual_asset_path=asset_ref,
            )
        )

    credits_body = (
        "Sources & Credits:\n" + "\n".join(attributions)
        if attributions
        else "Original visual breakdown & commentary."
    )
    slides.append(
        InstagramCarouselSlide(
            slide_index=len(slides),
            role="cta_and_credits",
            headline="Save & Follow for More",
            body_text=credits_body[:400],
            visual_asset_path=None,
        )
    )

    caption = f"{title}\n\n" + "\n".join(f"- {pt}" for pt in key_takeaways[:5])
    if attributions:
        caption += "\n\nCredits: " + " | ".join(attributions)

    return InstagramCarouselPack(
        episode_id=episode_id,
        caption=caption,
        slides=slides,
        attributions=list(attributions),
    )
