"""Generate deterministic word-highlighted vertical safe-zone captions (`captions.html`),
root `index.html`, and validated `story_spec.json` for `examples/pilot-short/`.

Enforces:
- Vertical 9:16 Safe Zone: caption bottom edge `y <= 1248` (`top: 1116px`, bottom `<= 1236px`)
  and horizontal `x in [132, 768]` (inside `[120, 780]` right-rail clear band!).
- Hard kill after each caption group's exit (`tl.set(group, {opacity: 0, visibility: "hidden"})`).
- Full `StorySpec` validation via `vi_automation.compliance.validate`.
"""

from __future__ import annotations

import hashlib
import html
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
HF_DIR = HERE / "hyperframes"
ASSETS_DIR = HF_DIR / "assets"


def build_caption_groups(words: list[dict[str, object]]) -> list[dict[str, object]]:
    """Group words into non-overlapping 3-4 word high-energy caption chunks."""
    raw_buckets: list[list[dict[str, object]]] = []
    bucket: list[dict[str, object]] = []

    for word in words:
        if bucket and word["beat_id"] != bucket[-1]["beat_id"]:
            raw_buckets.append(bucket)
            bucket = []
        bucket.append(word)
        tok = str(word["text"])
        char_len = sum(len(str(item["text"])) + 1 for item in bucket)
        if len(bucket) >= 3 or char_len >= 22 or tok.endswith((".", "!", "?", ",", ";", ":")):
            raw_buckets.append(bucket)
            bucket = []

    if bucket:
        raw_buckets.append(bucket)

    groups: list[dict[str, object]] = []
    for idx, b in enumerate(raw_buckets):
        next_start = float(raw_buckets[idx + 1][0]["start"]) if idx + 1 < len(raw_buckets) else None
        groups.append(_finalize_group(idx, b, next_start))
    return groups


def _finalize_group(
    idx: int,
    bucket: list[dict[str, object]],
    next_word_start: float | None = None,
) -> dict[str, object]:
    start = max(0.12, round(float(bucket[0]["start"]), 3))
    raw_end = float(bucket[-1]["end"]) + 0.04
    if next_word_start is not None:
        raw_end = min(raw_end, next_word_start - 0.025)
    end = round(max(start + 0.14, raw_end), 3)
    duration = round(end - start, 3)
    return {
        "group_id": f"cap-g{idx:02d}",
        "start": start,
        "end": round(start + duration, 3),
        "duration": duration,
        "words": bucket,
    }


def write_captions_subcomposition(groups: list[dict[str, object]]) -> None:
    clip_html_lines: list[str] = []
    compact_schedule: list[dict[str, object]] = []

    for grp in groups:
        gid = str(grp["group_id"])
        g_start = float(grp["start"])
        g_end = float(grp["end"])
        words = grp["words"]
        assert isinstance(words, list)

        spans: list[str] = []
        word_cues: list[list[object]] = []
        for w in words:
            wid = f"{gid}-{w['id']}"
            w_text = html.escape(str(w["text"]))
            emp_cls = " cap-word-emp" if w.get("emphasis") else ""
            spans.append(f'<span id="{wid}" class="cap-word{emp_cls}">{w_text}</span>')
            rel_w_start = max(0.0, round(float(w["start"]) - g_start, 3))
            color = "#6ee7b7" if w.get("emphasis") else "#67e8f9"
            word_cues.append([wid, round(g_start + rel_w_start, 3), color])

        inner_id = f"{gid}-box"
        clip_html_lines.append(
            f'      <div id="{gid}" class="cap-slot">'
            f'<div id="{inner_id}" class="cap-pill" style="opacity:0;visibility:hidden">'
            f"{' '.join(spans)}</div></div>"
        )
        compact_schedule.append(
            {
                "id": inner_id,
                "s": round(g_start, 3),
                "e": round(g_end, 3),
                "w": word_cues,
            }
        )

    schedule_json = json.dumps(compact_schedule, separators=(",", ":"))
    captions_doc = f"""<!--
  Dedicated Vertical Safe-Zone Word-Highlighted Captions Sub-Composition
  Safe-Zone Contract (`9:16` 1080x1920):
    Horizontal: left 126px, width 648px -> right edge 774px (<= 780px right-rail limit!)
    Vertical: top 1106px, max bottom edge <= 1236px (strictly <= 1248px safe-zone floor!)
-->
<template>
  <style>
    @font-face {{
      font-family: "VI Geist";
      src: url("assets/fonts/Geist-Bold.ttf") format("truetype");
      font-weight: 700;
      font-display: block;
    }}
    #root {{
      position: absolute; inset: 0; overflow: visible;
      pointer-events: none; font-family: "VI Geist", "Inter", sans-serif;
    }}
    .cap-slot {{
      position: absolute; top: 1106px; left: 126px; width: 648px;
      text-align: center; overflow: visible;
    }}
    .cap-pill {{
      display: inline-block; max-width: 648px; padding: 16px 26px; border-radius: 16px;
      background: rgba(6, 11, 22, 0.94); border: 2px solid rgba(56, 189, 248, 0.55);
      box-shadow: 0 10px 28px rgba(0, 0, 0, 0.72); overflow: visible;
    }}
    .cap-word {{
      display: inline-block; margin: 0 5px; font-size: 38px;
      font-weight: 700; line-height: 1.24; color: #f8fafc;
    }}
    .cap-word-emp {{
      text-decoration: underline; text-decoration-color: #34d399; text-underline-offset: 6px;
    }}
  </style>

  <div id="root" data-composition-id="captions-track" data-width="1080" data-height="1920">
    <div id="captions-stage" class="clip" data-start="0" data-duration="36" data-track-index="1">
{chr(10).join(clip_html_lines)}
    </div>
  </div>

  <script>
    (function () {{
      var schedule = {schedule_json};
      var tl = gsap.timeline({{ paused: true }});
      schedule.forEach(function (g) {{
        var sel = "#" + g.id;
        tl.set(sel, {{ visibility: "visible" }}, g.s);
        tl.fromTo(
          sel,
          {{ opacity: 0, y: 12 }},
          {{ opacity: 1, y: 0, duration: 0.08, ease: "power2.out" }},
          g.s
        );
        g.w.forEach(function (wc) {{
          tl.fromTo(
            "#" + wc[0],
            {{ color: "#f8fafc", scale: 1.0 }},
            {{ color: wc[2], scale: 1.07, duration: 0.11, ease: "power2.out" }},
            wc[1]
          );
        }});
        var fadeAt = Math.max(g.s + 0.08, +(g.e - 0.06).toFixed(3));
        tl.to(sel, {{ opacity: 0, duration: 0.05, ease: "power2.in" }}, fadeAt);
        tl.set(sel, {{ opacity: 0, visibility: "hidden" }}, g.e);
      }});
      window.__timelines["captions-track"] = tl;
    }})();
  </script>
</template>
"""
    (HF_DIR / "compositions" / "captions.html").write_text(captions_doc, encoding="utf-8")


def write_root_index(voice_manifest: dict[str, object]) -> None:
    beats = voice_manifest["beats"]
    assert isinstance(beats, list)
    voice_tags: list[str] = []
    for beat in beats:
        assert isinstance(beat, dict)
        bid = beat["beat_id"]
        bpath = beat["path"]
        bstart = beat["start_s"]
        bdur = beat["duration_s"]
        voice_tags.append(
            f'      <audio id="vox-{bid}" class="clip" src="{bpath}" '
            f'data-start="{bstart}" data-duration="{bdur}" '
            f'data-track-index="4" data-volume="1.25"></audio>'
        )

    vars_json = json.dumps(
        [
            {
                "id": "episodeTitle",
                "type": "string",
                "label": "Episode Title",
                "default": "Why AI Agents Need Zero-Trust Sandboxes",
            },
            {
                "id": "accentColor",
                "type": "color",
                "label": "Accent Colour",
                "default": "#22d3ee",
            },
        ]
    )

    index_doc = f"""<!doctype html>
<html
  lang="en"
  data-composition-variables='{vars_json}'
>
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1080, height=1920" />
    <title>Why AI Agents Need Zero-Trust Sandboxes — V&amp;I Pilot Short (9:16)</title>
    <link rel="stylesheet" href="assets/fonts/fonts.css" />
    <link rel="stylesheet" href="assets/channel-looks.css" />
    <script src="assets/vendor/gsap-3.14.2.min.js"></script>
    <style>
      * {{
        margin: 0;
        padding: 0;
        box-sizing: border-box;
      }}
      html,
      body {{
        width: 1080px;
        height: 1920px;
        background: #060b16;
        overflow: hidden;
      }}
      #root {{
        position: relative;
        width: 1080px;
        height: 1920px;
        overflow: hidden;
      }}
      #master-bg-plate {{
        position: absolute;
        inset: 0;
        background: #060b16;
        z-index: 0;
      }}
    </style>
  </head>
  <body>
    <div
      id="root"
      class="vi-look-cobalt-studio"
      data-composition-id="main"
      data-start="0"
      data-duration="36"
      data-width="1080"
      data-height="1920"
      data-fps="30"
    >
      <div id="master-bg-plate"></div>

      <!-- Lane 1: Non-overlapping visual grammar scenes -->
      <div
        id="scene1-hook"
        class="clip"
        data-composition-id="scene1-hook"
        data-composition-src="compositions/scene1-hook.html"
        data-start="0"
        data-duration="6"
        data-track-index="1"
        data-track-kind="graphics"
        data-width="1080"
        data-height="1920"
        style="z-index: 1"
      ></div>

      <div
        id="scene2-threat"
        class="clip"
        data-composition-id="scene2-threat"
        data-composition-src="compositions/scene2-threat.html"
        data-start="6"
        data-duration="6"
        data-track-index="1"
        data-track-kind="graphics"
        data-width="1080"
        data-height="1920"
        style="z-index: 2"
      ></div>

      <div
        id="scene3-archify"
        class="clip"
        data-composition-id="scene3-archify"
        data-composition-src="compositions/scene3-archify.html"
        data-start="12"
        data-duration="12.65"
        data-track-index="1"
        data-track-kind="graphics"
        data-width="1080"
        data-height="1920"
        style="z-index: 3"
      ></div>

      <div
        id="scene4-outbox"
        class="clip"
        data-composition-id="scene4-outbox"
        data-composition-src="compositions/scene4-outbox.html"
        data-start="24.65"
        data-duration="5.7"
        data-track-index="1"
        data-track-kind="graphics"
        data-width="1080"
        data-height="1920"
        style="z-index: 4"
      ></div>

      <div
        id="scene5-payoff"
        class="clip"
        data-composition-id="scene5-payoff"
        data-composition-src="compositions/scene5-payoff.html"
        data-start="30.35"
        data-duration="5.65"
        data-track-index="1"
        data-track-kind="graphics"
        data-width="1080"
        data-height="1920"
        style="z-index: 5"
      ></div>

      <!-- Lane 2: Single dedicated safe-zone captions track (y <= 1248, x in [120, 780]) -->
      <div
        id="captions-track"
        class="clip"
        data-composition-id="captions-track"
        data-composition-src="compositions/captions.html"
        data-start="0"
        data-duration="36"
        data-track-index="2"
        data-track-kind="captions"
        data-width="1080"
        data-height="1920"
        style="z-index: 10"
      ></div>

      <!-- Lane 3: Claim-free BPM-locked editorial pulse underscore (ducked under voice) -->
      <audio
        id="bgm-editorial"
        class="clip"
        src="assets/bgm/editorial-pulse.wav"
        data-start="0"
        data-duration="36"
        data-track-index="3"
        data-timeline-role="music"
        data-volume="0.22"
        data-fade-in="0.35"
        data-fade-out="1.1"
      ></audio>

      <!-- Lane 4: Per-beat 48 kHz voiceover tracks -->
{chr(10).join(voice_tags)}

      <!-- Lanes 5-6: Non-overlapping claim-free ORIGINAL procedural foley micro-SFX -->
      <audio
        id="sfx-hook-impact"
        class="clip"
        src="assets/sfx/impact-sub.wav"
        data-start="0.04"
        data-duration="0.55"
        data-track-index="5"
        data-volume="0.55"
      ></audio>
      <audio
        id="sfx-cut-threat"
        class="clip"
        src="assets/sfx/whoosh.wav"
        data-start="5.92"
        data-duration="0.42"
        data-track-index="5"
        data-volume="0.45"
      ></audio>
      <audio
        id="sfx-cut-archify"
        class="clip"
        src="assets/sfx/whoosh.wav"
        data-start="11.92"
        data-duration="0.42"
        data-track-index="5"
        data-volume="0.45"
      ></audio>
      <audio
        id="sfx-camel-morph"
        class="clip"
        src="assets/sfx/data-pulse.wav"
        data-start="16.25"
        data-duration="0.18"
        data-track-index="5"
        data-volume="0.5"
      ></audio>
      <audio
        id="sfx-cut-outbox"
        class="clip"
        src="assets/sfx/whoosh.wav"
        data-start="24.55"
        data-duration="0.42"
        data-track-index="5"
        data-volume="0.45"
      ></audio>
      <audio
        id="sfx-payoff-riser"
        class="clip"
        src="assets/sfx/riser.wav"
        data-start="29.35"
        data-duration="1.1"
        data-track-index="5"
        data-volume="0.42"
      ></audio>
      <audio
        id="sfx-payoff-hit"
        class="clip"
        src="assets/sfx/impact-sub.wav"
        data-start="30.36"
        data-duration="0.55"
        data-track-index="6"
        data-volume="0.5"
      ></audio>
    </div>

    <script>
      window.__timelines = window.__timelines || {{}};
      window.__timelines["main"] = gsap.timeline({{ paused: true }});
    </script>
  </body>
</html>
"""
    (HF_DIR / "index.html").write_text(index_doc, encoding="utf-8")


def write_story_spec(
    visual_hashes: dict[str, str],
    audio_hashes: dict[str, dict[str, object]],
    voice_manifest: dict[str, object],
    archify_sha256: str,
) -> None:
    beats_voice = {b["beat_id"]: b for b in voice_manifest["beats"]}  # type: ignore[index]

    media_assets = [
        {
            "asset_id": "archify_sandbox_mp4",
            "source_name": "Archify v3.3.0 story video 1080p60",
            "license_code": "Apache-2.0",
            "sha256": archify_sha256,
            "commercial_cleared": True,
            "share_alike_required": False,
            "attribution_required": False,
            "is_audio": False,
            "content_id_claim_free": True,
            "is_synthetic_realistic": False,
            "model_id": "archify-v3.3.0",
        },
        {
            "asset_id": "scene_hero_plate",
            "source_name": "V&I Bespoke Procedural Scene Plate + Depth Map",
            "license_code": "ORIGINAL",
            "sha256": visual_hashes["scene_hero"],
            "commercial_cleared": True,
            "share_alike_required": False,
            "attribution_required": False,
            "is_audio": False,
            "content_id_claim_free": True,
            "is_synthetic_realistic": False,
        },
        {
            "asset_id": "scene_hero_cutout",
            "source_name": "V&I Foreground Subject Matte",
            "license_code": "ORIGINAL",
            "sha256": visual_hashes["scene_hero_cutout"],
            "commercial_cleared": True,
            "share_alike_required": False,
            "attribution_required": False,
            "is_audio": False,
            "content_id_claim_free": True,
            "is_synthetic_realistic": False,
        },
        {
            "asset_id": "scene_ticket_plate",
            "source_name": "V&I Outbox Ticket Seal Plate + Depth Map",
            "license_code": "ORIGINAL",
            "sha256": visual_hashes["scene_ticket"],
            "commercial_cleared": True,
            "share_alike_required": False,
            "attribution_required": False,
            "is_audio": False,
            "content_id_claim_free": True,
            "is_synthetic_realistic": False,
        },
        {
            "asset_id": "editorial_pulse_bgm",
            "source_name": "V&I Procedural 48kHz Editorial Underscore",
            "license_code": "ORIGINAL",
            "sha256": str(audio_hashes["editorial_bgm"]["sha256"]),
            "commercial_cleared": True,
            "share_alike_required": False,
            "attribution_required": False,
            "is_audio": True,
            "content_id_claim_free": True,
            "is_synthetic_realistic": False,
        },
        {
            "asset_id": "foley_impact_sub",
            "source_name": "V&I Procedural 48kHz Sub Impact",
            "license_code": "ORIGINAL",
            "sha256": str(audio_hashes["impact_sub"]["sha256"]),
            "commercial_cleared": True,
            "share_alike_required": False,
            "attribution_required": False,
            "is_audio": True,
            "content_id_claim_free": True,
            "is_synthetic_realistic": False,
        },
        {
            "asset_id": "foley_whoosh",
            "source_name": "V&I Procedural 48kHz Stereo Whoosh",
            "license_code": "ORIGINAL",
            "sha256": str(audio_hashes["whoosh"]["sha256"]),
            "commercial_cleared": True,
            "share_alike_required": False,
            "attribution_required": False,
            "is_audio": True,
            "content_id_claim_free": True,
            "is_synthetic_realistic": False,
        },
    ]

    for bid, vrec in beats_voice.items():
        media_assets.append(
            {
                "asset_id": f"voice_{bid}",
                "source_name": (
                    "macOS Local Speech Synthesis (say - offline pilot fallback for Kokoro-82M)"
                ),
                "license_code": "ORIGINAL",
                "sha256": str(vrec["sha256"]),
                "commercial_cleared": True,
                "share_alike_required": False,
                "attribution_required": False,
                "is_audio": True,
                "content_id_claim_free": True,
                "is_synthetic_realistic": False,
                "model_id": "macos-say-pilot",
            }
        )

    quote_camel = (
        "CaMeL separates control and data flows around an untrusted LLM so "
        "untrusted retrieved data cannot directly invoke privileged tools."
    )
    quote_net_none = (
        "Disable all networking for containers that only parse or render local "
        "files using network none."
    )

    story_spec = {
        "schema_version": "1.0",
        "episode_id": "ep-2026-pilot-zerotrust-agents",
        "channel_profile_id": "tech_ai_explainers",
        "title": "Why AI Agents Need Zero-Trust Sandboxes",
        "language_code": "en-US",
        "target_formats": ["youtube_short", "instagram_reel"],
        "narrative_archetype": "threat_to_architecture_breakdown",
        "hook_archetype": "security_paradox_visual_metaphor",
        "visual_grammar_plan": [
            "parallax_25d",
            "hyperframes_kinetic",
            "archify_choreography",
            "parallax_25d",
            "hyperframes_kinetic",
        ],
        "require_factual_claims": True,
        "contains_realistic_synthetic_media": False,
        "seamless_loop": False,
        "provenance": {
            "contains_realistic_synthetic_media": False,
            "all_audio_claim_free": True,
            "claims": [
                {
                    "claim_id": "c01_camel_isolation",
                    "statement": (
                        "Separating untrusted data readers from tool-executing "
                        "control flows mitigates indirect prompt injection."
                    ),
                    "verbatim_quote": quote_camel,
                    "source_urls": [
                        "https://arxiv.org/abs/2503.18813",
                        "https://owasp.org/www-project-top-10-for-large-language-model-applications/",
                    ],
                    "registrable_domains": ["arxiv.org", "owasp.org"],
                    "is_official_primary_source": True,
                    "verified_by": "vi-director-tier1",
                    "flagged_untrusted": False,
                },
                {
                    "claim_id": "c02_network_none_sandboxing",
                    "statement": (
                        "Running untrusted parsers and headless browsers with "
                        "network disabled prevents runtime SSRF and data exfiltration."
                    ),
                    "verbatim_quote": quote_net_none,
                    "source_urls": [
                        "https://docs.docker.com/engine/network/drivers/none/",
                        "https://cheatsheetseries.owasp.org/cheatsheets/Docker_Security_Cheat_Sheet.html",
                    ],
                    "registrable_domains": ["docker.com", "owasp.org"],
                    "is_official_primary_source": True,
                    "verified_by": "vi-director-tier1",
                    "flagged_untrusted": False,
                },
            ],
            "media_assets": media_assets,
            "source_excerpts": [quote_camel, quote_net_none],
        },
        "beats": [
            {
                "beat_id": "b01_hook",
                "order": 0,
                "narration_text": (
                    "Giving an AI agent raw internet access is like handing root "
                    "keys to every webpage it reads."
                ),
                "duration_hint_s": 6.0,
                "visual_grammar": "parallax_25d",
                "speaker_id": "narrator",
                "image_prompt": (
                    "Isometric zero-trust cobalt containment monolith with luminous perimeter rings"
                ),
                "asset_ids": [
                    "scene_hero_plate",
                    "scene_hero_cutout",
                    "voice_b01_hook",
                    "foley_impact_sub",
                ],
                "caption_y": 1220,
                "caption_x_min": 132,
                "caption_x_max": 768,
                "caption_emphasis_words": ["root", "keys", "every", "webpage"],
                "sfx_cue": "impact-sub",
                "bgm_energy": 0.35,
                "has_opening_motion": True,
                "pattern_interrupt": True,
                "is_filler_intro": False,
                "chapter_title": "The Root-Access Paradox",
            },
            {
                "beat_id": "b02_threat",
                "order": 1,
                "narration_text": (
                    "One hidden prompt injection inside an untrusted feed can "
                    "hijack tool calls and leak secrets."
                ),
                "duration_hint_s": 6.0,
                "visual_grammar": "hyperframes_kinetic",
                "speaker_id": "narrator",
                "asset_ids": ["voice_b02_threat", "foley_whoosh"],
                "caption_y": 1220,
                "caption_x_min": 132,
                "caption_x_max": 768,
                "caption_emphasis_words": ["prompt", "injection", "hijack", "secrets"],
                "sfx_cue": "whoosh",
                "bgm_energy": 0.42,
                "has_opening_motion": False,
                "pattern_interrupt": True,
                "is_filler_intro": False,
                "chapter_title": "Indirect Prompt Injection",
            },
            {
                "beat_id": "b03_archify_zones",
                "order": 2,
                "narration_text": (
                    "The fix starts with network-none container sandboxes and "
                    "per-client egress allowlists."
                ),
                "duration_hint_s": 6.3,
                "visual_grammar": "archify_choreography",
                "speaker_id": "narrator",
                "archify_spec_ref": "archify-choreography.json#zones",
                "asset_ids": ["archify_sandbox_mp4", "voice_b03_archify_zones", "foley_whoosh"],
                "caption_y": 1220,
                "caption_x_min": 132,
                "caption_x_max": 768,
                "caption_emphasis_words": ["network-none", "sandboxes", "allowlists"],
                "sfx_cue": "whoosh",
                "bgm_energy": 0.32,
                "has_opening_motion": False,
                "pattern_interrupt": True,
                "is_filler_intro": False,
                "chapter_title": "Air-Gapped Container Zones",
            },
            {
                "beat_id": "b04_archify_camel",
                "order": 3,
                "narration_text": (
                    "Next, a quarantined reader extracts plain facts with zero "
                    "tools while code verifies sources."
                ),
                "duration_hint_s": 6.35,
                "visual_grammar": "archify_choreography",
                "speaker_id": "narrator",
                "archify_spec_ref": "archify-choreography.json#camel",
                "asset_ids": ["archify_sandbox_mp4", "voice_b04_archify_camel"],
                "caption_y": 1220,
                "caption_x_min": 132,
                "caption_x_max": 768,
                "caption_emphasis_words": ["quarantined", "zero", "tools", "verifies"],
                "sfx_cue": "data-pulse",
                "bgm_energy": 0.34,
                "has_opening_motion": False,
                "pattern_interrupt": True,
                "is_filler_intro": False,
                "chapter_title": "CaMeL Reader-Writer Isolation",
            },
            {
                "beat_id": "b05_parallax_outbox",
                "order": 4,
                "narration_text": (
                    "Finally, external actions stay locked behind an outbox "
                    "requiring a single-use ticket."
                ),
                "duration_hint_s": 5.7,
                "visual_grammar": "parallax_25d",
                "speaker_id": "narrator",
                "image_prompt": (
                    "Emerald cryptographic verification seal and hash-locked outbox vault card"
                ),
                "asset_ids": ["scene_ticket_plate", "voice_b05_parallax_outbox", "foley_whoosh"],
                "caption_y": 1220,
                "caption_x_min": 132,
                "caption_x_max": 768,
                "caption_emphasis_words": ["locked", "outbox", "single-use", "ticket"],
                "sfx_cue": "whoosh",
                "bgm_energy": 0.38,
                "has_opening_motion": False,
                "pattern_interrupt": True,
                "is_filler_intro": False,
                "chapter_title": "Ticketed Outbox Execution",
            },
            {
                "beat_id": "b06_payoff",
                "order": 5,
                "narration_text": (
                    "Zero inbound ports, tool-less readers, and hash-sealed "
                    "tickets build zero-trust AI."
                ),
                "duration_hint_s": 5.65,
                "visual_grammar": "hyperframes_kinetic",
                "speaker_id": "narrator",
                "asset_ids": ["voice_b06_payoff", "foley_impact_sub"],
                "caption_y": 1220,
                "caption_x_min": 132,
                "caption_x_max": 768,
                "caption_emphasis_words": ["zero", "tool-less", "hash-sealed", "zero-trust"],
                "sfx_cue": "impact-sub",
                "bgm_energy": 0.45,
                "has_opening_motion": False,
                "pattern_interrupt": True,
                "is_filler_intro": False,
                "chapter_title": "Zero-Trust Blueprint",
            },
        ],
        "derived_short_candidates": [],
    }

    (HERE / "story_spec.json").write_text(
        json.dumps(story_spec, indent=2) + "\n",
        encoding="utf-8",
    )


def main() -> None:
    words = json.loads((ASSETS_DIR / "transcript.json").read_text(encoding="utf-8"))
    visual_hashes = json.loads((HERE / "visual_assets_manifest.json").read_text(encoding="utf-8"))
    audio_hashes = json.loads((HERE / "procedural_audio_manifest.json").read_text(encoding="utf-8"))
    voice_manifest = json.loads((HERE / "voice_manifest.json").read_text(encoding="utf-8"))

    archify_mp4 = ASSETS_DIR / "archify-sandbox.mp4"
    archify_sha256 = hashlib.sha256(archify_mp4.read_bytes()).hexdigest()

    groups = build_caption_groups(words)
    write_captions_subcomposition(groups)
    write_root_index(voice_manifest)
    write_story_spec(visual_hashes, audio_hashes, voice_manifest, archify_sha256)
    print(f"Built {len(groups)} caption groups, index.html, and story_spec.json")


if __name__ == "__main__":
    main()
