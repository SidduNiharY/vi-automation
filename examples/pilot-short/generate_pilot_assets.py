"""Generate deterministic 1080x1920 bespoke scene plates, pixel-aligned depth maps,
and RGBA foreground subject cutouts for the Tier-1 9:16 Pilot Short (VSEC-39 ORIGINAL).
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

WIDTH = 1080
HEIGHT = 1920


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _lerp(a: float, b: float, t: float) -> int:
    return max(0, min(255, round(a + (b - a) * t)))


def generate_hero_sandbox_assets(assets_dir: Path) -> dict[str, str]:
    """Beat 1: Zero-Trust Sandbox Core — background plate, depth map, and RGBA cutout."""
    bg = Image.new("RGBA", (WIDTH, HEIGHT), (6, 11, 22, 255))
    bg_draw = ImageDraw.Draw(bg)

    # Vertical atmospheric gradient + subtle cobalt horizon glow
    for y in range(HEIGHT):
        v = y / HEIGHT
        r = _lerp(5, 13, math.sin(v * math.pi) ** 1.4)
        g = _lerp(10, 28, math.sin(v * math.pi) ** 1.2)
        b = _lerp(20, 56, math.sin(v * math.pi))
        bg_draw.line([(0, y), (WIDTH, y)], fill=(r, g, b, 255))

    # Radial architectural light cone behind the subject
    glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    glow_draw.ellipse((120, 290, 960, 1130), fill=(34, 211, 238, 74))
    glow_draw.ellipse((240, 400, 840, 1000), fill=(56, 189, 248, 96))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=88))
    bg = Image.alpha_composite(bg, glow)
    bg_draw = ImageDraw.Draw(bg)

    # Perspective cyber-grid floor & ceiling lines
    cx, horizon_y = WIDTH // 2, 740
    for i in range(-9, 10):
        x_end = cx + i * 135
        bg_draw.line(
            [(cx + i * 26, horizon_y + 180), (x_end, HEIGHT)], fill=(34, 211, 238, 38), width=2
        )
        bg_draw.line([(cx + i * 22, horizon_y - 240), (x_end, 0)], fill=(56, 189, 248, 24), width=2)
    for step in range(1, 13):
        yy = int(horizon_y + 180 + (step / 12) ** 1.75 * (HEIGHT - horizon_y - 180))
        bg_draw.line([(60, yy), (WIDTH - 60, yy)], fill=(34, 211, 238, 34), width=2)

    # Concentric isolation perimeter rings in midground
    for rad, alpha in [(390, 52), (320, 68), (255, 84)]:
        bg_draw.ellipse(
            (cx - rad, 715 - rad, cx + rad, 715 + rad),
            outline=(56, 189, 248, alpha),
            width=3,
        )

    # Foreground RGBA Subject Cutout (Zero-Trust Containment Monolith)
    # Positioned y=536..926 so "ZERO TRUST" (y=350..446) is 100% clear and
    # "SANDBOX" (y=446..540) kisses the top peak cleanly with zero obscured letters!
    fg = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    fg_draw = ImageDraw.Draw(fg)

    # Outer containment shield silhouette (hexagonal prism monolith)
    monolith_pts = [
        (540, 536),
        (712, 620),
        (712, 840),
        (540, 926),
        (368, 840),
        (368, 620),
    ]
    shadow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).polygon(monolith_pts, fill=(3, 7, 15, 210))
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=22))
    fg = Image.alpha_composite(fg, shadow)
    fg_draw = ImageDraw.Draw(fg)

    fg_draw.polygon(monolith_pts, fill=(12, 23, 43, 248), outline=(34, 211, 238, 255), width=5)

    # Inner faceted core planes
    fg_draw.polygon(
        [(540, 536), (712, 620), (540, 710), (368, 620)],
        fill=(20, 40, 72, 252),
        outline=(125, 211, 252, 220),
        width=3,
    )
    fg_draw.polygon(
        [(368, 620), (540, 710), (540, 926), (368, 840)],
        fill=(10, 20, 38, 252),
        outline=(34, 211, 238, 190),
        width=3,
    )
    fg_draw.polygon(
        [(540, 710), (712, 620), (712, 840), (540, 926)],
        fill=(15, 31, 56, 252),
        outline=(52, 211, 153, 200),
        width=3,
    )

    # Glowing zero-trust lock core emblem in center of monolith
    fg_draw.ellipse(
        (476, 668, 604, 796), fill=(6, 15, 30, 255), outline=(52, 211, 153, 255), width=5
    )
    fg_draw.rounded_rectangle((504, 724, 576, 772), radius=9, fill=(34, 211, 238, 245))
    fg_draw.arc((514, 690, 566, 744), start=180, end=360, fill=(248, 250, 252, 255), width=7)

    # Composite full hero still (for 2.5D shader fallback) + aligned grayscale depth map
    hero_composite = Image.alpha_composite(bg, fg).convert("RGB")
    depth = Image.new("L", (WIDTH, HEIGHT), 28)
    d_draw = ImageDraw.Draw(depth)
    for y in range(HEIGHT):
        # Floor perspective gradient (nearer at bottom, deeper at horizon)
        dist_val = int(30 + 85 * abs((y - horizon_y) / HEIGHT))
        d_draw.line([(0, y), (WIDTH, y)], fill=dist_val)
    d_draw.ellipse((cx - 340, 715 - 340, cx + 340, 715 + 340), fill=128)
    d_draw.polygon(monolith_pts, fill=236)
    d_draw.ellipse((476, 668, 604, 796), fill=252)
    depth = depth.filter(ImageFilter.GaussianBlur(radius=10))

    bg_path = assets_dir / "scene-hero-bg.png"
    fg_path = assets_dir / "scene-hero-cutout.png"
    comp_path = assets_dir / "scene-hero.png"
    depth_path = assets_dir / "scene-hero-depth.png"

    bg.convert("RGB").save(bg_path, format="PNG")
    fg.save(fg_path, format="PNG")
    hero_composite.save(comp_path, format="PNG")
    depth.save(depth_path, format="PNG")

    return {
        "scene_hero_bg": _sha256(bg_path),
        "scene_hero_cutout": _sha256(fg_path),
        "scene_hero": _sha256(comp_path),
        "scene_hero_depth": _sha256(depth_path),
    }


def generate_ticket_outbox_assets(assets_dir: Path) -> dict[str, str]:
    """Beat 5: Cryptographic Outbox Seal — 2.5D scene + depth map + foreground seal cutout."""
    bg = Image.new("RGBA", (WIDTH, HEIGHT), (6, 12, 22, 255))
    draw = ImageDraw.Draw(bg)
    for y in range(HEIGHT):
        v = y / HEIGHT
        draw.line(
            [(0, y), (WIDTH, y)],
            fill=(_lerp(6, 14, v), _lerp(13, 26, 1 - abs(v - 0.45)), _lerp(24, 48, 1 - v), 255),
        )

    aura = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    ImageDraw.Draw(aura).ellipse((150, 340, 930, 1120), fill=(52, 211, 153, 72))
    aura = aura.filter(ImageFilter.GaussianBlur(radius=92))
    bg = Image.alpha_composite(bg, aura)
    draw = ImageDraw.Draw(bg)

    # Vault bus rails
    for offset in (-260, -130, 0, 130, 260):
        draw.line([(540 + offset, 260), (540 + offset, 1280)], fill=(52, 211, 153, 36), width=2)
    for ry in (420, 580, 740, 900, 1060):
        draw.line([(160, ry), (920, ry)], fill=(34, 211, 238, 34), width=2)

    fg = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    fdraw = ImageDraw.Draw(fg)
    # Tamper-evident cryptographic ticket card positioned y=556..938 so "SHA-256 / TICKET SEAL"
    # stays 100% readable above while subtly kissing behind the top luminous edge!
    fdraw.rounded_rectangle(
        (256, 556, 824, 938),
        radius=30,
        fill=(11, 24, 42, 250),
        outline=(52, 211, 153, 255),
        width=5,
    )
    fdraw.rounded_rectangle(
        (292, 588, 788, 652),
        radius=14,
        fill=(16, 38, 62, 255),
        outline=(34, 211, 238, 180),
        width=2,
    )
    # Checkmark verification medallion
    fdraw.ellipse((456, 676, 624, 844), fill=(6, 28, 34, 255), outline=(52, 211, 153, 255), width=6)
    fdraw.line(
        [(502, 764), (532, 794), (584, 730)], fill=(52, 211, 153, 255), width=11, joint="curve"
    )
    # Hash bars
    for idx, bar_w in enumerate((380, 300)):
        by = 868 + idx * 24
        fdraw.rounded_rectangle((310, by, 310 + bar_w, by + 12), radius=6, fill=(56, 189, 248, 190))

    comp = Image.alpha_composite(bg, fg).convert("RGB")
    depth = Image.new("L", (WIDTH, HEIGHT), 42)
    ddraw = ImageDraw.Draw(depth)
    ddraw.ellipse((180, 360, 900, 1080), fill=118)
    ddraw.rounded_rectangle((256, 556, 824, 938), radius=30, fill=228)
    ddraw.ellipse((456, 676, 624, 844), fill=254)
    depth = depth.filter(ImageFilter.GaussianBlur(radius=9))

    comp_path = assets_dir / "scene-ticket.png"
    depth_path = assets_dir / "scene-ticket-depth.png"
    cutout_path = assets_dir / "scene-ticket-cutout.png"
    bg_path = assets_dir / "scene-ticket-bg.png"

    bg.convert("RGB").save(bg_path, format="PNG")
    fg.save(cutout_path, format="PNG")
    comp.save(comp_path, format="PNG")
    depth.save(depth_path, format="PNG")

    return {
        "scene_ticket_bg": _sha256(bg_path),
        "scene_ticket_cutout": _sha256(cutout_path),
        "scene_ticket": _sha256(comp_path),
        "scene_ticket_depth": _sha256(depth_path),
    }


def main() -> None:
    assets_dir = Path(__file__).resolve().parent / "hyperframes" / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    hashes = {}
    hashes.update(generate_hero_sandbox_assets(assets_dir))
    hashes.update(generate_ticket_outbox_assets(assets_dir))
    manifest_path = Path(__file__).resolve().parent / "visual_assets_manifest.json"
    manifest_path.write_text(json.dumps(hashes, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(hashes, indent=2))


if __name__ == "__main__":
    main()
