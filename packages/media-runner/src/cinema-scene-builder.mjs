/**
 * U35 Zero-Slideshow Cinema Scene Builder (`packages/media-runner/src/cinema-scene-builder.mjs`).
 *
 * Strictly offline (`network_mode: none` safe, zero external CDN URLs):
 * - Completely retires the dark text-card slideshow layout.
 * - For beats with a real Blender 3D render (`blenderImageDataUri`), renders edge-to-edge
 *   full-bleed 3D art with ONLY a clean word-synced subtitle in the vertical safe zone
 *   (`y <= 1248`, `x in [120, 888]`) and subtle cinema vignette.
 * - For non-Blender beats, renders full-bleed illustrated SVG/canvas visual storytelling scenes
 *   distinctly styled for all 4 YouTube studio genres:
 *     1. `zack_3d`: bright clinical studio radial cyclorama + 3D-shaded cutaway/subject vector
 *        illustration + subtle callout pointer arrow + bold 2-4 word kinetic subtitle.
 *     2. `fern_mystery`: moody noir volumetric spotlight rays, atmospheric fog depth layers,
 *        dramatic dark diorama + featureless silhouette artwork, subtle grain & editorial subtitle.
 *     3. `kurzgesagt_visual`: vibrant cosmic/layered geometric vector artwork, glowing planets &
 *        scale rings, flat-shaded focal subject, punchy bold subtitle.
 *     4. `cinematic_thriller`: anamorphic cinema frame with warm-key / teal-rim illustrated scene
 *        layers, depth parallax silhouettes, suspenseful cinema captions.
 */

import { escapeHtml } from "../components/editorial-ui-frames.mjs";

export const STUDIO_STYLES = Object.freeze([
  "auto_mix",
  "explainer_3d",
  "character_story_3d",
  "zack_3d",
  "fern_mystery",
  "kurzgesagt_visual",
  "cinematic_thriller",
]);

function resolveEffectiveStyle(studioStyle, beatIndex) {
  const norm = String(studioStyle || "auto_mix").trim().toLowerCase();
  if (norm === "explainer_3d") {
    return "zack_3d";
  }
  if (norm === "character_story_3d") {
    return "cinematic_thriller";
  }
  if (norm === "auto_mix" || !STUDIO_STYLES.includes(norm)) {
    const cycle = ["zack_3d", "fern_mystery", "kurzgesagt_visual", "cinematic_thriller"];
    return cycle[beatIndex % cycle.length];
  }
  return norm;
}

function formatAssCentiseconds(totalCs) {
  const safeCs = Math.max(0, Math.round(Number(totalCs) || 0));
  const cs = safeCs % 100;
  const totalSec = Math.floor(safeCs / 100);
  const sec = totalSec % 60;
  const min = Math.floor(totalSec / 60) % 60;
  const hr = Math.floor(totalSec / 3600);
  return `${hr}:${String(min).padStart(2, "0")}:${String(sec).padStart(2, "0")}.${String(cs).padStart(2, "0")}`;
}

function escapeAssPlainText(raw) {
  return String(raw ?? "")
    .replaceAll("\\", "\\\\")
    .replaceAll("{", "\\{")
    .replaceAll("}", "\\}")
    .replace(/\r?\n/g, " ")
    .trim();
}

/**
 * Phase 14 clean solid-white outlined Shorts captions (`@zackdfilms` & `@HisYTStory` grammar).
 * - Universal 9:16 safe zone: `MarginL=192, MarginR=192, MarginV=680` (`x in [192, 888]`, `y_bottom = 1240`).
 * - Solid white (`&H00FFFFFF`), thick black outline (`7.5`), soft shadow (`3`), ZERO yellow karaoke flashes.
 * - Strictly clamped so `chunk[i].endCs <= chunk[i + 1].startCs` (zero overlapping Dialogue lines).
 */
export function buildCleanShortsAssSubtitle(
  beats,
  {
    width = 1080,
    height = 1920,
    studioStyle = "explainer_3d",
    captionFont = null,
    captionWordsPerChunk = null,
  } = {},
) {
  const normStyle = String(studioStyle || "explainer_3d").trim().toLowerCase();
  const defaultFont =
    normStyle === "character_story_3d" ? "Rubik ExtraBold" : "Montserrat ExtraBold";
  const fontName =
    typeof captionFont === "string" && captionFont.trim().length > 0
      ? captionFont.trim()
      : defaultFont;

  const defaultChunkSize = normStyle === "character_story_3d" ? 1 : 2;
  const parsedChunk = Number(captionWordsPerChunk);
  const wordsPerChunk = Number.isFinite(parsedChunk) && parsedChunk >= 1
    ? Math.min(3, Math.max(1, Math.round(parsedChunk)))
    : defaultChunkSize;

  const isVertical = height > width;
  const fontSize = isVertical ? 84 : 64;
  const marginL = isVertical ? 192 : 180;
  const marginR = isVertical ? 192 : 180;
  const marginV = isVertical ? 680 : 84;
  const outline = isVertical ? "7.5" : "5.5";

  const headerLines = [
    "[Script Info]",
    "ScriptType: v4.00+",
    `PlayResX: ${width}`,
    `PlayResY: ${height}`,
    "ScaledBorderAndShadow: yes",
    "WrapStyle: 2",
    "",
    "[V4+ Styles]",
    "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
    `Style: ShortsClean,${fontName},${fontSize},&H00FFFFFF,&H00FFFFFF,&H00000000,&H99000000,0,0,0,0,100,100,0,0,1,${outline},3,2,${marginL},${marginR},${marginV},1`,
    "",
    "[Events]",
    "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
  ];

  // Collect raw word chunks across all beats first so cross-beat boundaries never overlap
  const rawChunks = [];
  let fallbackCursorMs = 0;

  for (const beat of beats || []) {
    const beatDurMs = Math.max(
      600,
      Math.round(Number(beat.duration_sec || beat.target_duration_sec || 2.5) * 1000),
    );
    const beatStartMs = Number.isFinite(Number(beat.start_ms))
      ? Number(beat.start_ms)
      : Number.isFinite(Number(beat.start_sec))
        ? Math.round(Number(beat.start_sec) * 1000)
        : fallbackCursorMs;

    const rawWords = Array.isArray(beat.word_timestamps) ? beat.word_timestamps : [];
    const wordEntries =
      rawWords.length > 0
        ? rawWords
        : String(beat.narration || beat.on_screen_caption || "")
            .split(/\s+/)
            .filter(Boolean)
            .map((word, idx, arr) => {
              const step = beatDurMs / Math.max(1, arr.length);
              return {
                word,
                start_ms: Math.round(beatStartMs + idx * step),
                end_ms: Math.round(beatStartMs + (idx + 1) * step),
              };
            });

    for (let i = 0; i < wordEntries.length; i += wordsPerChunk) {
      const slice = wordEntries.slice(i, i + wordsPerChunk);
      const text = slice
        .map((item) => escapeAssPlainText(item.word))
        .filter(Boolean)
        .join(" ");
      if (!text) continue;
      const startMs = Math.max(0, Number(slice[0]?.start_ms ?? beatStartMs));
      const endMs = Math.max(
        startMs + 60,
        Number(slice[slice.length - 1]?.end_ms ?? startMs + 250),
      );
      rawChunks.push({
        startCs: Math.round(startMs / 10),
        endCs: Math.round(endMs / 10),
        text,
      });
    }

    fallbackCursorMs = Math.max(fallbackCursorMs + beatDurMs, beatStartMs + beatDurMs);
  }

  // Sort monotonically and strictly clamp chunk[i].endCs <= chunk[i+1].startCs (ZERO overlap!)
  rawChunks.sort((a, b) => a.startCs - b.startCs || a.endCs - b.endCs);
  const dialogueLines = [];
  let prevEndCs = 0;
  for (let i = 0; i < rawChunks.length; i += 1) {
    const curr = rawChunks[i];
    const startCs = Math.max(prevEndCs, curr.startCs);
    const nextStartCs = i + 1 < rawChunks.length ? rawChunks[i + 1].startCs : null;
    let endCs = Math.max(startCs + 1, curr.endCs);
    if (nextStartCs !== null && nextStartCs > startCs) {
      endCs = Math.min(endCs, nextStartCs);
    }
    if (endCs <= startCs) {
      continue;
    }
    prevEndCs = endCs;
    dialogueLines.push(
      `Dialogue: 0,${formatAssCentiseconds(startCs)},${formatAssCentiseconds(endCs)},ShortsClean,,0,0,0,,${curr.text}`,
    );
  }

  return {
    assText: `${[...headerLines, ...dialogueLines].join("\n")}\n`,
    eventCount: dialogueLines.length,
    fontName,
    wordsPerChunk,
    marginL,
    marginR,
    marginV,
  };
}

function compactKineticSubtitle(beat) {
  const raw = String(beat.on_screen_caption || beat.narration || beat.on_screen_title || "").trim();
  if (!raw) {
    return "WATCH CLOSELY";
  }
  const words = raw.split(/\s+/).filter(Boolean);
  // Keep vertical subtitles crisp and readable inside safe zone (max 10 words, highlight punch phrase)
  return words.slice(0, 10).join(" ");
}

function splitLeadHighlight(subtitle) {
  const words = subtitle.split(/\s+/).filter(Boolean);
  if (words.length <= 3) {
    return { lead: "", highlight: subtitle };
  }
  const cut = Math.max(1, words.length - 3);
  return {
    lead: words.slice(0, cut).join(" "),
    highlight: words.slice(cut).join(" "),
  };
}

/**
 * Render rich, full-bleed style-matched SVG visual art (zero text-card boxes!).
 */
export function renderStyleIllustrationSvg({
  style,
  accent = "#38bdf8",
  beatIndex = 0,
  width = 1080,
  height = 1920,
  primaryProp = "cutaway_chamber",
  calloutLabel = "",
}) {
  const safeAccent = /^#[0-9a-fA-F]{6}$/.test(String(accent || "")) ? accent : "#38bdf8";
  const cx = Math.round(width * 0.5);
  const cy = Math.round(height * (height > width ? 0.39 : 0.46));
  const shift = ((beatIndex % 4) - 1.5) * 28;
  const safeCallout = escapeHtml(String(calloutLabel || "").slice(0, 26).toUpperCase());

  if (style === "zack_3d") {
    return `<svg class="scene-art" viewBox="0 0 ${width} ${height}" aria-hidden="true">
  <defs>
    <radialGradient id="zackCyc" cx="50%" cy="38%" r="72%">
      <stop offset="0%" stop-color="#f8fafc"/>
      <stop offset="55%" stop-color="#cbd5e1"/>
      <stop offset="100%" stop-color="#64748b"/>
    </radialGradient>
    <radialGradient id="zackShell" cx="35%" cy="30%" r="70%">
      <stop offset="0%" stop-color="#ffffff"/>
      <stop offset="55%" stop-color="#94a3b8"/>
      <stop offset="100%" stop-color="#334155"/>
    </radialGradient>
    <radialGradient id="zackCore" cx="40%" cy="35%" r="65%">
      <stop offset="0%" stop-color="#fda4af"/>
      <stop offset="55%" stop-color="#e11d48"/>
      <stop offset="100%" stop-color="#881337"/>
    </radialGradient>
    <filter id="softShadow" x="-20%" y="-20%" width="140%" height="140%">
      <feDropShadow dx="0" dy="28" stdDeviation="24" flood-color="#0f172a" flood-opacity="0.32"/>
    </filter>
  </defs>
  <rect width="${width}" height="${height}" fill="url(#zackCyc)"/>
  <ellipse cx="${cx}" cy="${cy + 310}" rx="340" ry="66" fill="#0f172a" opacity="0.18"/>
  <g transform="translate(${shift}, 0)" filter="url(#softShadow)">
    <circle cx="${cx}" cy="${cy}" r="275" fill="url(#zackShell)"/>
    <path d="M ${cx} ${cy - 275} A 275 275 0 0 1 ${cx + 275} ${cy} L ${cx} ${cy} Z" fill="#1e293b" opacity="0.88"/>
    <circle cx="${cx}" cy="${cy}" r="158" fill="url(#zackCore)"/>
    <ellipse cx="${cx}" cy="${cy}" rx="225" ry="68" fill="none" stroke="${safeAccent}" stroke-width="14" transform="rotate(-18 ${cx} ${cy})"/>
    <circle cx="${cx - 88}" cy="${cy - 92}" r="42" fill="#ffffff" opacity="0.35"/>
    <line x1="${cx + 150}" y1="${cy - 120}" x2="${cx + 290}" y2="${cy - 230}" stroke="#0f172a" stroke-width="6" stroke-linecap="round"/>
    <circle cx="${cx + 150}" cy="${cy - 120}" r="12" fill="${safeAccent}"/>
  </g>
  ${safeCallout ? `<text x="${cx + 110}" y="${cy - 252}" fill="#0f172a" font-family="Liberation Sans,DejaVu Sans,sans-serif" font-size="30" font-weight="800" letter-spacing="2">${safeCallout}</text>` : ""}
</svg>`;
  }

  if (style === "fern_mystery") {
    return `<svg class="scene-art" viewBox="0 0 ${width} ${height}" aria-hidden="true">
  <defs>
    <linearGradient id="fernSky" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#050811"/>
      <stop offset="52%" stop-color="#0f172a"/>
      <stop offset="100%" stop-color="#02040a"/>
    </linearGradient>
    <linearGradient id="spotBeam" x1="50%" y1="0%" x2="50%" y2="100%">
      <stop offset="0%" stop-color="${safeAccent}" stop-opacity="0.46"/>
      <stop offset="70%" stop-color="${safeAccent}" stop-opacity="0.08"/>
      <stop offset="100%" stop-color="#020617" stop-opacity="0"/>
    </linearGradient>
    <radialGradient id="fogGlow" cx="50%" cy="62%" r="55%">
      <stop offset="0%" stop-color="#334155" stop-opacity="0.45"/>
      <stop offset="100%" stop-color="#020617" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect width="${width}" height="${height}" fill="url(#fernSky)"/>
  <polygon points="${cx - 70},0 ${cx + 70},0 ${cx + 420},${cy + 360} ${cx - 420},${cy + 360}" fill="url(#spotBeam)"/>
  <rect x="0" y="${cy + 260}" width="${width}" height="${height - cy - 260}" fill="#070c18"/>
  <ellipse cx="${cx}" cy="${cy + 270}" rx="460" ry="120" fill="url(#fogGlow)"/>
  <g transform="translate(${shift}, 0)">
    <rect x="${cx - 320}" y="${cy - 180}" width="170" height="440" rx="8" fill="#111827" stroke="#1e293b" stroke-width="3"/>
    <rect x="${cx + 150}" y="${cy - 240}" width="190" height="500" rx="8" fill="#0f172a" stroke="#1e293b" stroke-width="3"/>
    <circle cx="${cx}" cy="${cy - 105}" r="58" fill="#1e293b" stroke="${safeAccent}" stroke-width="4"/>
    <path d="M ${cx - 108} ${cy + 260} C ${cx - 104} ${cy + 20} ${cx - 64} ${cy - 30} ${cx} ${cy - 30} C ${cx + 64} ${cy - 30} ${cx + 104} ${cy + 20} ${cx + 108} ${cy + 260} Z" fill="#111827" stroke="#334155" stroke-width="3"/>
    <line x1="0" y1="${cy + 260}" x2="${width}" y2="${cy + 260}" stroke="${safeAccent}" stroke-opacity="0.35" stroke-width="2"/>
  </g>
</svg>`;
  }

  if (style === "kurzgesagt_visual") {
    return `<svg class="scene-art" viewBox="0 0 ${width} ${height}" aria-hidden="true">
  <defs>
    <linearGradient id="kurzBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#1e1b4b"/>
      <stop offset="50%" stop-color="#312e81"/>
      <stop offset="100%" stop-color="#0f172a"/>
    </linearGradient>
    <radialGradient id="planetGrad" cx="32%" cy="28%" r="72%">
      <stop offset="0%" stop-color="#fde047"/>
      <stop offset="48%" stop-color="#fb923c"/>
      <stop offset="100%" stop-color="#e11d48"/>
    </radialGradient>
  </defs>
  <rect width="${width}" height="${height}" fill="url(#kurzBg)"/>
  <circle cx="${cx - 320}" cy="${cy - 320}" r="14" fill="#fde047" opacity="0.85"/>
  <circle cx="${cx + 340}" cy="${cy - 240}" r="22" fill="#38bdf8" opacity="0.75"/>
  <circle cx="${cx - 260}" cy="${cy + 260}" r="18" fill="#4ade80" opacity="0.75"/>
  <g transform="translate(${shift}, 0)">
    <circle cx="${cx}" cy="${cy}" r="350" fill="none" stroke="${safeAccent}" stroke-width="5" stroke-dasharray="18 16" opacity="0.48"/>
    <circle cx="${cx}" cy="${cy}" r="265" fill="none" stroke="#f472b6" stroke-width="4" opacity="0.55"/>
    <circle cx="${cx}" cy="${cy}" r="200" fill="url(#planetGrad)"/>
    <ellipse cx="${cx}" cy="${cy + 16}" rx="310" ry="74" fill="none" stroke="#38bdf8" stroke-width="18" transform="rotate(-14 ${cx} ${cy})"/>
    <circle cx="${cx + 260}" cy="${cy - 65}" r="42" fill="#22d3ee"/>
    <circle cx="${cx - 220}" cy="${cy + 145}" r="28" fill="#a78bfa"/>
  </g>
</svg>`;
  }

  // cinematic_thriller: dramatic anamorphic warm-key / teal-rim illustrated layers
  return `<svg class="scene-art" viewBox="0 0 ${width} ${height}" aria-hidden="true">
  <defs>
    <linearGradient id="thrillerBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#042f2e"/>
      <stop offset="48%" stop-color="#0f172a"/>
      <stop offset="100%" stop-color="#451a03"/>
    </linearGradient>
    <radialGradient id="rimFlare" cx="72%" cy="32%" r="52%">
      <stop offset="0%" stop-color="#f59e0b" stop-opacity="0.65"/>
      <stop offset="55%" stop-color="#ea580c" stop-opacity="0.16"/>
      <stop offset="100%" stop-color="#000000" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="tealBack" cx="26%" cy="44%" r="55%">
      <stop offset="0%" stop-color="#14b8a6" stop-opacity="0.5"/>
      <stop offset="100%" stop-color="#000000" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect width="${width}" height="${height}" fill="url(#thrillerBg)"/>
  <rect width="${width}" height="${height}" fill="url(#rimFlare)"/>
  <rect width="${width}" height="${height}" fill="url(#tealBack)"/>
  <g transform="translate(${shift}, 0)">
    <polygon points="0,${cy + 340} ${cx - 120},${cy + 40} ${cx + 210},${cy + 220} ${width},${cy + 340} ${width},${height} 0,${height}" fill="#020617" opacity="0.88"/>
    <polygon points="${cx - 180},${cy + 290} ${cx},${cy - 220} ${cx + 180},${cy + 290}" fill="#0b1120" stroke="${safeAccent}" stroke-width="5"/>
    <line x1="0" y1="${cy - 40}" x2="${width}" y2="${cy - 40}" stroke="#f59e0b" stroke-opacity="0.32" stroke-width="4"/>
    <circle cx="${cx}" cy="${cy - 40}" r="96" fill="none" stroke="#f59e0b" stroke-width="8" opacity="0.72"/>
    <text x="${cx}" y="${cy + 320}" text-anchor="middle" fill="none" data-prop="${escapeHtml(primaryProp)}"></text>
  </g>
</svg>`;
}

/**
 * Build a zero-slideshow, full-bleed cinema beat HTML scene (real Blender 3D OR illustrated art).
 * Captions stay strictly inside the 9:16 vertical safe zone (`y <= 1248`, `x in [120, 888]`).
 */
export function buildCinemaBeatSceneHtml({
  beat,
  job,
  beatIndex = 0,
  totalBeats = 12,
  blenderImageDataUri = null,
  bgDataUri = null,
  omitSubtitle = false,
}) {
  const width = Number(job.width || 1080);
  const height = Number(job.height || 1920);
  const isVertical = height > width;
  const effectiveStyle = resolveEffectiveStyle(job.studio_style || beat.studio_style, beatIndex);
  const accent = /^#[0-9a-fA-F]{6}$/.test(String(beat.accent_color || ""))
    ? beat.accent_color
    : effectiveStyle === "zack_3d"
      ? "#0284c7"
      : effectiveStyle === "fern_mystery"
        ? "#f59e0b"
        : effectiveStyle === "kurzgesagt_visual"
          ? "#38bdf8"
          : "#f97316";

  const subtitle = compactKineticSubtitle(beat);
  const { lead, highlight } = splitLeadHighlight(subtitle);
  const primaryProp = beat.scene_3d?.primary_prop || "cutaway_chamber";
  const hasRealVisual = Boolean(blenderImageDataUri || bgDataUri);
  const fullBleedUri = blenderImageDataUri || bgDataUri;

  const visualLayer = hasRealVisual
    ? `<img class="cinema-plate" src="${fullBleedUri}" alt="" />`
    : renderStyleIllustrationSvg({
        style: effectiveStyle,
        accent,
        beatIndex,
        width,
        height,
        primaryProp,
        calloutLabel: beat.on_screen_title || beat.act || "",
      });

  // Caption strictly inside safe zone: vertical y in [1030, 1235] (<= 1248), x in [120, 888]
  const subtitleCss = isVertical
    ? "position:absolute;left:120px;width:740px;top:1035px;max-height:210px;text-align:center;"
    : "position:absolute;left:180px;right:180px;bottom:76px;max-height:175px;text-align:center;";

  const subtitleOverlayLines = omitSubtitle
    ? []
    : [
        '  <div class="subtitle-scrim"></div>',
        '  <div class="kinetic-subtitle" data-safe-zone="shorts">',
        `    <p class="sub-line">${lead ? `${escapeHtml(lead)} ` : ""}<span class="sub-accent">${escapeHtml(highlight)}</span></p>`,
        "  </div>",
      ];

  return [
    "<!doctype html>",
    '<html lang="en">',
    "<head>",
    '  <meta charset="utf-8">',
    `  <title>${escapeHtml(job.title || job.episode_id || "Cinema Beat")}</title>`,
    "  <style>",
    "    *{box-sizing:border-box}",
    `    html,body{margin:0;padding:0;width:${width}px;height:${height}px;overflow:hidden;position:relative;background:#020617;font-family:"Liberation Sans","DejaVu Sans","Noto Sans",sans-serif}`,
    "    .cinema-plate,.scene-art{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;display:block}",
    "    .cinema-vignette{position:absolute;inset:0;pointer-events:none;background:radial-gradient(circle at 50% 42%, transparent 50%, rgba(2,6,23,0.46) 100%)}",
    "    .subtitle-scrim{position:absolute;left:0;right:0;bottom:0;height:42%;pointer-events:none;background:linear-gradient(180deg, rgba(2,6,23,0) 0%, rgba(2,6,23,0.62) 60%, rgba(2,6,23,0.88) 100%)}",
    `    .kinetic-subtitle{${subtitleCss}z-index:4;padding:10px 20px}`,
    `    .sub-line{margin:0;display:inline-block;padding:10px 22px;border-radius:16px;background:rgba(2,6,23,0.58);font-size:${isVertical ? 52 : 44}px;font-weight:900;line-height:1.14;letter-spacing:0.01em;color:#ffffff;text-shadow:0 4px 16px rgba(0,0,0,0.9)}`,
    `    .sub-accent{color:${accent}}`,
    "  </style>",
    "</head>",
    `<body data-cinema-style="${escapeHtml(effectiveStyle)}" data-has-blender="${blenderImageDataUri ? "true" : "false"}" data-omit-subtitle="${omitSubtitle ? "true" : "false"}" data-beat-index="${beatIndex}" data-total-beats="${totalBeats}">`,
    `  ${visualLayer}`,
    '  <div class="cinema-vignette"></div>',
    ...subtitleOverlayLines,
    "</body>",
    "</html>",
  ].join("\n");
}
