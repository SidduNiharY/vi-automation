#!/usr/bin/env node
/**
 * Offline no-network 60fps renderer worker for `vi-renderer` (VSEC-06, VSEC-07, U30).
 *
 * Watches `/data/render-bundles/<episode_id>/render_job.json` inside `network_mode: none`:
 * 1. Builds broadcast-grade self-contained offline HTML5 scenes (zero external URLs, offline
 *    fonts Liberation/DejaVu/Noto Sans, editorial UI frames, speaker badges, kinetic progress
 *    bar, vertical captions strictly bounded inside y <= 1248, x in [120, 780]).
 * 2. Renders crisp 1080x1920 or 1920x1080 beat PNGs via Headless Chromium.
 * 3. Composites all beat PNGs at 60fps CFR (`-r 60 -vsync cfr`) with smooth Ken Burns zoom/pan
 *    + xfade transitions + narration.wav + subtle procedural ambient pulse sidechain-ducked
 *    under voice + EBU R128 -14 LUFS loudness (`-movflags +faststart`, `yuv420p`, preserving
 *    metadata — never `-map_metadata -1`) into:
 *    - `<variant>_master.mp4` (1080p60)
 *    - `<variant>_proxy.mp4`  (720p30 fast-streaming HTTP 206 proxy)
 *    - `review-beats.jpg`     (3x2 contact sheet via FFmpeg tile)
 *    - `review-phone.jpg`     (hero first-beat phone preview thumbnail)
 * 4. Computes exact SHA-256 digests and atomically writes `render_result.json`.
 */

import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

import {
  EDITORIAL_UI_FRAME_IDS,
  escapeHtml,
  renderEditorialUiFrame,
} from "./components/editorial-ui-frames.mjs";

const SAFE_EPISODE_RE = /^[a-z0-9][a-z0-9_-]{2,127}$/;
const DEFAULT_CHROME_PATH = process.env.CHROME_PATH || "/usr/bin/chromium";
const DEFAULT_FFMPEG_BIN = process.env.FFMPEG_BIN || "ffmpeg";
const DEFAULT_BUNDLES_DIR = process.env.VI_RENDER_BUNDLES_DIR || "/data/render-bundles";
const DEFAULT_OUT_DIR = process.env.VI_RENDER_OUT_DIR || "/data/render-out";

const SPEAKER_LABELS = {
  narrator: { label: "HOST", badgeBg: "#0284c7", badgeInk: "#f0f9ff" },
  challenger: { label: "CHALLENGER", badgeBg: "#e11d48", badgeInk: "#fff1f2" },
  quote: { label: "SOURCE QUOTE", badgeBg: "#d97706", badgeInk: "#fffbeb" },
};

function sha256File(filePath) {
  const hash = createHash("sha256");
  hash.update(fs.readFileSync(filePath));
  return hash.digest("hex");
}

function atomicWriteJson(filePath, payload) {
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  const tmpPath = path.join(
    path.dirname(filePath),
    `.vi-render-${process.pid}-${Date.now()}.tmp`,
  );
  fs.writeFileSync(tmpPath, `${JSON.stringify(payload, null, 2)}\n`, { mode: 0o644 });
  fs.renameSync(tmpPath, filePath);
}

function resolveFrameProps(beat, job) {
  const title = beat.on_screen_title || job.title || "Studio Story";
  const narration = beat.narration || "";
  const visualCue = beat.visual_cue || "";
  return {
    appName: String(job.channel_profile_id || "STUDIO").replaceAll("_", " ").toUpperCase(),
    kicker: String(beat.act || "INSIGHT").toUpperCase(),
    title,
    headline: title,
    subtitle: visualCue || "Verified local studio breakdown",
    body: visualCue || narration.slice(0, 96),
    caption: visualCue || narration.slice(0, 96),
    brand: "V&I STUDIO",
    cta: "Review full breakdown",
    steps: ["1. Isolate Inputs", "2. Lock 60fps Audio", "3. Verify & Ship"],
    author: "Studio Desk",
    handle: "@vi_local_studio",
    text: narration.slice(0, 110),
    metrics: "60fps CFR  |  Local $0",
    track: title,
    artist: "V&I Local Studio",
    timestamp: `BEAT ${beat.beat_id || "01"}`,
    tint: beat.accent_color || "#f59e0b",
  };
}

/**
 * Generate a self-contained offline HTML5 scene for one beat (zero external URLs, strict safe zone).
 */
export function buildOfflineBeatSceneHtml({
  beat,
  job,
  beatIndex,
  totalBeats,
  bgDataUri = null,
}) {
  const width = Number(job.width || 1080);
  const height = Number(job.height || 1920);
  const isVertical = height > width;
  const accent = /^#[0-9a-fA-F]{6}$/.test(String(beat.accent_color || ""))
    ? beat.accent_color
    : "#38bdf8";
  const speakerKey = String(beat.speaker_id || "narrator").toLowerCase();
  const speaker = SPEAKER_LABELS[speakerKey] || SPEAKER_LABELS.narrator;
  const progressPct = Math.max(8, Math.min(100, Math.round(((beatIndex + 1) / Math.max(1, totalBeats)) * 100)));

  const requestedFrame = String(beat.frame_style || "frame-liquid-bg-hero");
  const frameId = EDITORIAL_UI_FRAME_IDS.includes(requestedFrame)
    ? requestedFrame
    : "frame-liquid-bg-hero";
  const renderedFrame = renderEditorialUiFrame(frameId, resolveFrameProps(beat, job), {
    elementId: `card-${beatIndex}`,
  });

  const bgCss = bgDataUri
    ? `background-image: linear-gradient(180deg, rgba(7,11,22,0.58) 0%, rgba(7,11,22,0.78) 65%, rgba(5,8,18,0.94) 100%), url("${bgDataUri}"); background-size: cover; background-position: center;`
    : `background: radial-gradient(circle at 24% 20%, ${accent}33 0%, transparent 45%), linear-gradient(160deg, #070b16 0%, #0f172a 55%, #020617 100%);`;

  const captionBoxCss = isVertical
    ? "position:absolute;left:120px;width:660px;top:940px;max-height:290px;overflow:hidden;"
    : "position:absolute;left:140px;right:140px;bottom:76px;max-height:220px;overflow:hidden;";

  const stageCardCss = isVertical
    ? "position:absolute;left:120px;width:740px;top:290px;max-height:600px;overflow:hidden;"
    : "position:absolute;left:140px;right:140px;top:210px;max-height:540px;overflow:hidden;";

  return [
    "<!doctype html>",
    '<html lang="en">',
    "<head>",
    '  <meta charset="utf-8">',
    `  <title>${escapeHtml(job.title || job.episode_id || "Beat")}</title>`,
    "  <style>",
    `    *{box-sizing:border-box}`,
    `    html,body{margin:0;padding:0;width:${width}px;height:${height}px;overflow:hidden;font-family:"Liberation Sans","DejaVu Sans","Noto Sans",sans-serif;color:#f8fafc;${bgCss}}`,
    `    .progress-track{position:absolute;top:0;left:0;right:0;height:14px;background:rgba(148,163,184,0.22)}`,
    `    .progress-fill{height:100%;width:${progressPct}%;background:${accent}}`,
    `    .top-bar{position:absolute;top:${isVertical ? 140 : 54}px;left:${isVertical ? 120 : 140}px;right:${isVertical ? 200 : 140}px;display:flex;align-items:center;justify-content:space-between;gap:16px}`,
    `    .speaker-pill{display:inline-flex;align-items:center;gap:10px;padding:12px 24px;border-radius:999px;background:${speaker.badgeBg};color:${speaker.badgeInk};font-size:30px;font-weight:800;letter-spacing:0.08em;box-shadow:0 10px 30px rgba(0,0,0,0.35)}`,
    `    .beat-counter{font-size:30px;font-weight:700;color:#cbd5e1;letter-spacing:0.08em}`,
    `    .card-stage{${stageCardCss}}`,
    `    .caption-safe{${captionBoxCss}background:rgba(2,6,23,0.88);border-left:10px solid ${accent};border-radius:20px;padding:24px 28px;box-shadow:0 18px 46px rgba(0,0,0,0.55)}`,
    `    .caption-kicker{font-size:29px;font-weight:700;letter-spacing:0.1em;color:${accent};margin-bottom:8px;text-transform:uppercase}`,
    `    .caption-text{font-size:${isVertical ? 38 : 36}px;font-weight:700;line-height:1.25;color:#f8fafc;margin:0}`,
    `    ${renderedFrame.css}`,
    "  </style>",
    "</head>",
    "<body>",
    '  <div class="progress-track"><div class="progress-fill"></div></div>',
    '  <header class="top-bar">',
    `    <span class="speaker-pill">${escapeHtml(speaker.label)}</span>`,
    `    <span class="beat-counter">${beatIndex + 1} / ${totalBeats}</span>`,
    "  </header>",
    `  <section class="card-stage">${renderedFrame.html}</section>`,
    '  <section class="caption-safe" data-safe-zone="shorts">',
    `    <div class="caption-kicker">${escapeHtml(beat.on_screen_title || beat.act || "STORY")}</div>`,
    `    <p class="caption-text">${escapeHtml(beat.narration || "")}</p>`,
    "  </section>",
    "</body>",
    "</html>",
  ].join("\n");
}

function renderHtmlToPng({ htmlPath, pngPath, width, height, chromePath }) {
  const args = [
    "--headless=new",
    "--no-sandbox",
    "--disable-gpu",
    "--disable-dev-shm-usage",
    "--disable-background-networking",
    "--disable-default-apps",
    "--disable-extensions",
    "--disable-sync",
    "--metrics-recording-only",
    "--no-first-run",
    "--hide-scrollbars",
    `--window-size=${width},${height}`,
    `--screenshot=${pngPath}`,
    pathToFileURL(htmlPath).href,
  ];
  execFileSync(chromePath, args, { stdio: "pipe", timeout: 45_000 });
  if (!fs.existsSync(pngPath) || fs.statSync(pngPath).size === 0) {
    throw new Error(`Chromium failed to emit beat PNG: ${pngPath}`);
  }
}

const DEFAULT_XFADE_SEC = 0.28;

/**
 * Build bounded-thread FFmpeg args to render ONE still beat PNG into a smooth 60fps Ken Burns clip.
 * IMPORTANT: Uses single still image (`-i beatPng`, NO `-loop 1`) with `zoompan=d=<frames>` so
 * FFmpeg never multiplies looped input frames by `d`, keeping peak RAM < 300 MB and threads < 20.
 */
export function buildBeatClipArgs({
  beatPngPath,
  outputClipPath,
  durationSec,
  beatIndex = 0,
  width,
  height,
  fps = 60,
  ffmpegBin = DEFAULT_FFMPEG_BIN,
}) {
  const safeDur = Math.max(0.8, Number(durationSec || 3.5));
  const frames = Math.max(fps, Math.round(safeDur * fps));
  const zoomDir = beatIndex % 2 === 0 ? `1.0+0.055*on/${frames}` : `1.055-0.055*on/${frames}`;
  const vf =
    `scale=${width}:${height}:force_original_aspect_ratio=increase,` +
    `crop=${width}:${height},` +
    `zoompan=z='${zoomDir}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=${frames}:s=${width}x${height}:fps=${fps},` +
    `format=yuv420p,setsar=1`;

  return {
    command: ffmpegBin,
    args: [
      "-hide_banner",
      "-loglevel",
      "error",
      "-y",
      "-threads",
      "2",
      "-filter_threads",
      "1",
      "-i",
      beatPngPath,
      "-vf",
      vf,
      "-frames:v",
      String(frames),
      "-r",
      String(fps),
      "-vsync",
      "cfr",
      "-c:v",
      "libx264",
      "-preset",
      "veryfast",
      "-crf",
      "18",
      "-pix_fmt",
      "yuv420p",
      "-an",
      outputClipPath,
    ],
  };
}

/**
 * Build lightweight bounded-thread FFmpeg args to xfade pre-rendered beat clips + ducked ambient
 * pulse + EBU R128 -14 LUFS narration into the final 60fps CFR master MP4.
 */
export function buildClipsCompositeArgs({
  clipPaths,
  clipDurations,
  narrationWavPath,
  masterMp4Path,
  fps = 60,
  xfadeSec = DEFAULT_XFADE_SEC,
  ffmpegBin = DEFAULT_FFMPEG_BIN,
}) {
  const args = [
    "-hide_banner",
    "-loglevel",
    "error",
    "-y",
    "-threads",
    "2",
    "-filter_threads",
    "1",
    "-filter_complex_threads",
    "1",
  ];
  const totalDur = clipDurations.reduce((acc, d) => acc + d, 0);

  for (let i = 0; i < clipPaths.length; i += 1) {
    args.push("-i", clipPaths[i]);
  }
  const audioInputIdx = clipPaths.length;
  args.push("-i", narrationWavPath);

  const filterLines = [];
  for (let i = 0; i < clipPaths.length; i += 1) {
    filterLines.push(`[${i}:v]fps=${fps},settb=1/${fps},setpts=PTS-STARTPTS,format=yuv420p[v${i}]`);
  }

  let currentVideo = "v0";
  let runningOffset = 0;
  for (let i = 1; i < clipPaths.length; i += 1) {
    runningOffset += Math.max(0.4, clipDurations[i - 1] - xfadeSec);
    const nextLabel = `vx${i}`;
    filterLines.push(
      `[${currentVideo}][v${i}]xfade=transition=fade:duration=${xfadeSec.toFixed(2)}:offset=${runningOffset.toFixed(3)}[${nextLabel}]`,
    );
    currentVideo = nextLabel;
  }

  // Subtle procedural stereo ambient pulse bed sidechain-ducked under narration + EBU R128 -14 LUFS
  const bedDur = Math.max(1.0, totalDur + 0.5).toFixed(2);
  filterLines.push(
    `sine=frequency=110:sample_rate=48000:duration=${bedDur},` +
      `aformat=channel_layouts=stereo,volume=-28dB[bgm_raw]`,
  );
  filterLines.push(
    `[${audioInputIdx}:a]aformat=sample_rates=48000:channel_layouts=stereo,asplit=2[vo_sc][vo_mix]`,
  );
  filterLines.push(
    `[bgm_raw][vo_sc]sidechaincompress=threshold=0.04:ratio=6:attack=15:release=220[bgm_ducked]`,
  );
  filterLines.push(
    `[vo_mix][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=2,` +
      `loudnorm=I=-14:TP=-1.2:LRA=11[aout]`,
  );

  args.push(
    "-filter_complex",
    filterLines.join(";"),
    "-map",
    `[${currentVideo}]`,
    "-map",
    "[aout]",
    "-r",
    String(fps),
    "-vsync",
    "cfr",
    "-c:v",
    "libx264",
    "-preset",
    "fast",
    "-crf",
    "20",
    "-pix_fmt",
    "yuv420p",
    "-c:a",
    "aac",
    "-ar",
    "48000",
    "-ac",
    "2",
    "-b:a",
    "192k",
    "-map_metadata",
    "0",
    "-movflags",
    "+faststart",
    "-shortest",
    masterMp4Path,
  );
  return { command: ffmpegBin, args };
}

/**
 * Build single-pass bounded-thread FFmpeg args for 60fps CFR Ken Burns + xfade + ducked ambient
 * pulse + -14 LUFS (single still image `-i` per beat — NEVER `-loop 1` combined with `zoompan=d=`).
 */
export function buildMasterCompositeArgs({
  beatPngs,
  beatDurations,
  narrationWavPath,
  masterMp4Path,
  width,
  height,
  fps = 60,
  ffmpegBin = DEFAULT_FFMPEG_BIN,
}) {
  const args = [
    "-hide_banner",
    "-loglevel",
    "error",
    "-y",
    "-threads",
    "2",
    "-filter_threads",
    "1",
    "-filter_complex_threads",
    "1",
  ];
  const xfadeDur = DEFAULT_XFADE_SEC;
  const totalDur = beatDurations.reduce((acc, d) => acc + d, 0);

  for (let i = 0; i < beatPngs.length; i += 1) {
    // Single still-image input ONLY (no `-loop 1 -t`) because `zoompan=d=<frames>` generates the clip!
    args.push("-i", beatPngs[i]);
  }

  const audioInputIdx = beatPngs.length;
  args.push("-i", narrationWavPath);

  const filterLines = [];
  for (let i = 0; i < beatPngs.length; i += 1) {
    const clipDur = i < beatPngs.length - 1 ? beatDurations[i] + xfadeDur : beatDurations[i];
    const frames = Math.max(fps, Math.round(clipDur * fps));
    const zoomDir = i % 2 === 0 ? `1.0+0.055*on/${frames}` : `1.055-0.055*on/${frames}`;
    filterLines.push(
      `[${i}:v]scale=${width}:${height}:force_original_aspect_ratio=increase,` +
        `crop=${width}:${height},` +
        `zoompan=z='${zoomDir}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=${frames}:s=${width}x${height}:fps=${fps},` +
        `format=yuv420p,setsar=1[v${i}]`,
    );
  }

  let currentVideo = "v0";
  let runningOffset = 0;
  for (let i = 1; i < beatPngs.length; i += 1) {
    runningOffset += Math.max(0.4, beatDurations[i - 1] - xfadeDur);
    const nextLabel = `vx${i}`;
    filterLines.push(
      `[${currentVideo}][v${i}]xfade=transition=fade:duration=${xfadeDur.toFixed(2)}:offset=${runningOffset.toFixed(3)}[${nextLabel}]`,
    );
    currentVideo = nextLabel;
  }

  // Subtle procedural stereo ambient pulse bed sidechain-ducked under narration + EBU R128 -14 LUFS
  const bedDur = Math.max(1.0, totalDur + 0.5).toFixed(2);
  filterLines.push(
    `sine=frequency=110:sample_rate=48000:duration=${bedDur},` +
      `aformat=channel_layouts=stereo,volume=-28dB[bgm_raw]`,
  );
  filterLines.push(
    `[${audioInputIdx}:a]aformat=sample_rates=48000:channel_layouts=stereo,asplit=2[vo_sc][vo_mix]`,
  );
  filterLines.push(
    `[bgm_raw][vo_sc]sidechaincompress=threshold=0.04:ratio=6:attack=15:release=220[bgm_ducked]`,
  );
  filterLines.push(
    `[vo_mix][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=2,` +
      `loudnorm=I=-14:TP=-1.2:LRA=11[aout]`,
  );

  args.push(
    "-filter_complex",
    filterLines.join(";"),
    "-map",
    `[${currentVideo}]`,
    "-map",
    "[aout]",
    "-r",
    String(fps),
    "-vsync",
    "cfr",
    "-c:v",
    "libx264",
    "-preset",
    "fast",
    "-crf",
    "20",
    "-pix_fmt",
    "yuv420p",
    "-c:a",
    "aac",
    "-ar",
    "48000",
    "-ac",
    "2",
    "-b:a",
    "192k",
    "-map_metadata",
    "0",
    "-movflags",
    "+faststart",
    "-shortest",
    masterMp4Path,
  );
  return { command: ffmpegBin, args };
}

export function buildReviewProxyArgs({
  masterMp4Path,
  proxyMp4Path,
  width,
  height,
  ffmpegBin = DEFAULT_FFMPEG_BIN,
}) {
  const isVertical = height > width;
  const proxyW = isVertical ? 720 : 1280;
  const proxyH = isVertical ? 1280 : 720;
  return {
    command: ffmpegBin,
    args: [
      "-hide_banner",
      "-loglevel",
      "error",
      "-y",
      "-threads",
      "2",
      "-filter_threads",
      "1",
      "-i",
      masterMp4Path,
      "-vf",
      `scale=${proxyW}:${proxyH}:force_original_aspect_ratio=decrease,pad=${proxyW}:${proxyH}:(ow-iw)/2:(oh-ih)/2:black,fps=30,format=yuv420p`,
      "-r",
      "30",
      "-vsync",
      "cfr",
      "-c:v",
      "libx264",
      "-preset",
      "veryfast",
      "-crf",
      "26",
      "-pix_fmt",
      "yuv420p",
      "-c:a",
      "aac",
      "-ar",
      "48000",
      "-ac",
      "2",
      "-b:a",
      "128k",
      "-map_metadata",
      "0",
      "-movflags",
      "+faststart",
      proxyMp4Path,
    ],
  };
}

function buildReviewArtifacts({ beatPngs, outDir, ffmpegBin }) {
  const phoneJpg = path.join(outDir, "review-phone.jpg");
  execFileSync(
    ffmpegBin,
    [
      "-hide_banner",
      "-loglevel",
      "error",
      "-y",
      "-threads",
      "2",
      "-filter_threads",
      "1",
      "-i",
      beatPngs[0],
      "-vf",
      "scale=540:-2",
      "-q:v",
      "3",
      phoneJpg,
    ],
    { stdio: "pipe", timeout: 30_000 },
  );

  // Build 3x2 visual contact sheet from up to 6 beat PNGs via FFmpeg tile
  const sheetInputs = [];
  for (let i = 0; i < 6; i += 1) {
    sheetInputs.push(beatPngs[Math.min(i, beatPngs.length - 1)]);
  }
  const tileArgs = [
    "-hide_banner",
    "-loglevel",
    "error",
    "-y",
    "-threads",
    "2",
    "-filter_threads",
    "1",
    "-filter_complex_threads",
    "1",
  ];
  const scaleNodes = [];
  const concatInputs = [];
  for (let i = 0; i < sheetInputs.length; i += 1) {
    tileArgs.push("-i", sheetInputs[i]);
    scaleNodes.push(`[${i}:v]scale=360:-2[s${i}]`);
    concatInputs.push(`[s${i}]`);
  }
  const beatsJpg = path.join(outDir, "review-beats.jpg");
  tileArgs.push(
    "-filter_complex",
    `${scaleNodes.join(";")};${concatInputs.join("")}concat=n=6:v=1:a=0,tile=3x2:margin=8:padding=8:color=0x0f172a[sheet]`,
    "-map",
    "[sheet]",
    "-frames:v",
    "1",
    "-q:v",
    "3",
    beatsJpg,
  );
  execFileSync(ffmpegBin, tileArgs, { stdio: "pipe", timeout: 30_000 });
  return { reviewPhone: phoneJpg, reviewBeats: beatsJpg };
}

/**
 * Process a single `render_job.json` bundle inside `network_mode: none`.
 */
export function processRenderJob(
  renderJobPath,
  {
    outRoot = DEFAULT_OUT_DIR,
    chromePath = DEFAULT_CHROME_PATH,
    ffmpegBin = DEFAULT_FFMPEG_BIN,
  } = {},
) {
  const job = JSON.parse(fs.readFileSync(renderJobPath, "utf8"));
  const bundleDir = path.dirname(renderJobPath);
  const episodeId = String(job.episode_id || path.basename(bundleDir)).trim();
  if (!SAFE_EPISODE_RE.test(episodeId)) {
    throw new Error(`Unsafe episode_id in render_job.json: ${episodeId}`);
  }

  const beats = Array.isArray(job.beats) ? job.beats : [];
  if (beats.length === 0) {
    throw new Error(`render_job.json for ${episodeId} has no beats`);
  }

  const width = Number(job.width || 1080);
  const height = Number(job.height || 1920);
  const fps = Number(job.fps || process.env.VI_RENDER_FPS || 60);
  const variantPrefix = String(job.variant_prefix || (height > width ? "short_9x16" : "long_16x9"));
  const narrationWavPath = path.join(bundleDir, String(job.audio_wav || "narration.wav"));
  if (!fs.existsSync(narrationWavPath)) {
    throw new Error(`Missing narration audio in bundle: ${narrationWavPath}`);
  }

  const epOutDir = path.join(outRoot, episodeId);
  fs.mkdirSync(epOutDir, { recursive: true });

  const workDir = fs.mkdtempSync(path.join(os.tmpdir(), `vi-render-${episodeId}-`));
  try {
    const beatPngs = [];
    const beatDurations = [];

    for (let i = 0; i < beats.length; i += 1) {
      const beat = beats[i];
      let bgDataUri = null;
      if (beat.bg_image) {
        const bgAbs = path.resolve(bundleDir, String(beat.bg_image));
        if (bgAbs.startsWith(path.resolve(bundleDir)) && fs.existsSync(bgAbs)) {
          bgDataUri = `data:image/png;base64,${fs.readFileSync(bgAbs).toString("base64")}`;
        }
      }

      const html = buildOfflineBeatSceneHtml({
        beat,
        job,
        beatIndex: i,
        totalBeats: beats.length,
        bgDataUri,
      });
      const htmlPath = path.join(workDir, `beat_${i}.html`);
      const pngPath = path.join(workDir, `beat_${i}.png`);
      fs.writeFileSync(htmlPath, html, "utf8");

      if (fs.existsSync(chromePath)) {
        renderHtmlToPng({ htmlPath, pngPath, width, height, chromePath });
      } else if (beat.bg_image && fs.existsSync(path.join(bundleDir, String(beat.bg_image)))) {
        fs.copyFileSync(path.join(bundleDir, String(beat.bg_image)), pngPath);
      } else {
        throw new Error(`Chromium binary missing at ${chromePath}`);
      }

      beatPngs.push(pngPath);
      beatDurations.push(Math.max(0.8, Number(beat.duration_sec || beat.duration_hint_s || 3.5)));
    }

    const masterMp4Path = path.join(epOutDir, `${variantPrefix}_master.mp4`);
    const proxyMp4Path = path.join(epOutDir, `${variantPrefix}_proxy.mp4`);

    // Render each beat PNG sequentially into a bounded-thread 60fps Ken Burns clip (peak RAM < 300 MB,
    // peak threads < 20 — well within vi-renderer's pids_limit: 256 & mem_limit: 4g).
    const clipPaths = [];
    const clipDurations = [];
    for (let i = 0; i < beatPngs.length; i += 1) {
      const clipDur =
        i < beatPngs.length - 1 ? beatDurations[i] + DEFAULT_XFADE_SEC : beatDurations[i];
      const clipPath = path.join(workDir, `clip_${i}.mp4`);
      const clipCmd = buildBeatClipArgs({
        beatPngPath: beatPngs[i],
        outputClipPath: clipPath,
        durationSec: clipDur,
        beatIndex: i,
        width,
        height,
        fps,
        ffmpegBin,
      });
      execFileSync(clipCmd.command, clipCmd.args, { stdio: "pipe", timeout: 120_000 });
      clipPaths.push(clipPath);
      clipDurations.push(clipDur);
    }

    const compositeCmd = buildClipsCompositeArgs({
      clipPaths,
      clipDurations,
      narrationWavPath,
      masterMp4Path,
      fps,
      xfadeSec: DEFAULT_XFADE_SEC,
      ffmpegBin,
    });
    execFileSync(compositeCmd.command, compositeCmd.args, { stdio: "pipe", timeout: 180_000 });

    const proxyCmd = buildReviewProxyArgs({
      masterMp4Path,
      proxyMp4Path,
      width,
      height,
      ffmpegBin,
    });
    execFileSync(proxyCmd.command, proxyCmd.args, { stdio: "pipe", timeout: 120_000 });

    const { reviewPhone, reviewBeats } = buildReviewArtifacts({
      beatPngs,
      outDir: epOutDir,
      ffmpegBin,
    });

    const totalDurationSec = Number(
      beatDurations.reduce((acc, d) => acc + d, 0).toFixed(3),
    );
    const result = {
      schema_version: "1.0",
      status: "ok",
      episode_id: episodeId,
      variant_prefix: variantPrefix,
      width,
      height,
      fps,
      duration_sec: totalDurationSec,
      master_mp4: masterMp4Path,
      master_sha256: sha256File(masterMp4Path),
      proxy_mp4: proxyMp4Path,
      proxy_sha256: sha256File(proxyMp4Path),
      review_beats_jpg: reviewBeats,
      review_phone_jpg: reviewPhone,
      beat_count: beats.length,
    };
    atomicWriteJson(path.join(epOutDir, "render_result.json"), result);
    return result;
  } finally {
    fs.rmSync(workDir, { recursive: true, force: true });
  }
}

export function scanOnce({
  bundlesDir = DEFAULT_BUNDLES_DIR,
  outRoot = DEFAULT_OUT_DIR,
  chromePath = DEFAULT_CHROME_PATH,
  ffmpegBin = DEFAULT_FFMPEG_BIN,
} = {}) {
  if (!fs.existsSync(bundlesDir)) {
    return [];
  }
  const rendered = [];
  for (const entry of fs.readdirSync(bundlesDir, { withFileTypes: true })) {
    if (!entry.isDirectory() || !SAFE_EPISODE_RE.test(entry.name)) {
      continue;
    }
    const jobPath = path.join(bundlesDir, entry.name, "render_job.json");
    const resultPath = path.join(outRoot, entry.name, "render_result.json");
    if (!fs.existsSync(jobPath) || fs.existsSync(resultPath)) {
      continue;
    }
    try {
      const res = processRenderJob(jobPath, { outRoot, chromePath, ffmpegBin });
      console.log(
        JSON.stringify({
          service: "vi-renderer",
          event: "rendered",
          episode_id: res.episode_id,
          fps: res.fps,
          duration_sec: res.duration_sec,
          master_sha256: res.master_sha256.slice(0, 12),
        }),
      );
      rendered.push(res.episode_id);
    } catch (err) {
      console.error(
        JSON.stringify({
          service: "vi-renderer",
          event: "render_error",
          episode_id: entry.name,
          error: String(err?.message || err),
        }),
      );
      atomicWriteJson(resultPath, {
        schema_version: "1.0",
        status: "error",
        episode_id: entry.name,
        error: String(err?.message || err),
      });
    }
  }
  return rendered;
}

const isMainModule =
  process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);

if (isMainModule) {
  let stopping = false;
  let busy = false;
  const onStop = () => {
    stopping = true;
  };
  process.on("SIGTERM", onStop);
  process.on("SIGINT", onStop);

  console.log(
    JSON.stringify({
      service: "vi-renderer",
      status: "ready",
      network_mode: "none",
      node: process.version,
      chromium_present: fs.existsSync(DEFAULT_CHROME_PATH),
      bundles_dir_present: fs.existsSync(DEFAULT_BUNDLES_DIR),
      out_dir_present: fs.existsSync(DEFAULT_OUT_DIR),
    }),
  );

  const timer = setInterval(() => {
    if (stopping) {
      clearInterval(timer);
      console.log(JSON.stringify({ service: "vi-renderer", status: "stopped" }));
      process.exit(0);
    }
    if (busy) {
      return;
    }
    busy = true;
    try {
      scanOnce();
    } finally {
      busy = false;
    }
  }, 2000);
}
