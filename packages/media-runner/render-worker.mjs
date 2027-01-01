#!/usr/bin/env node
/**
 * Offline no-network 60fps Cinema Renderer Worker (`vi-renderer`, VSEC-06, VSEC-07, U35).
 *
 * Watches `/data/render-bundles/<episode_id>/render_job.json` inside `network_mode: none`:
 * 1. Renders ZERO-SLIDESHOW full-bleed cinema scenes via `src/cinema-scene-builder.mjs`
 *    (using real Blender 3D frames when `beat.blender_media_path` is present, or full-bleed
 *    style-matched illustrated art for `zack_3d`, `fern_mystery`, `kurzgesagt_visual`,
 *    `cinematic_thriller`) with clean word-synced vertical safe-zone subtitles (`y <= 1248`).
 * 2. Renders each beat sequentially into bounded-thread 60fps CFR Ken Burns clips
 *    (`-threads 2 -filter_threads 1`, single still input `-i beat_k.png` — NEVER `-loop 1`
 *    combined with `zoompan=d=`).
 * 3. Composites clips with snappy `0.18s` transitions (`fade`/`wipeleft`/`smoothup`) + subtle
 *    cinema vignette + pre-mixed CC0 Foley/Score `mixed_master.wav` (ZERO 110 Hz sine hum!)
 *    preserving metadata (`-map_metadata 0`, `+faststart`, `yuv420p`) into:
 *    - `<variant>_master.mp4` (1080p60)
 *    - `<variant>_proxy.mp4`  (720p30 fast-streaming HTTP 206 proxy)
 *    - `review-beats.jpg`     (3x2 visual contact sheet via FFmpeg `tile`)
 *    - `review-phone.jpg`     (hero first-beat thumbnail)
 * 4. Computes exact SHA-256 digests and atomically writes `render_result.json`.
 */

import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

import {
  buildCinemaBeatSceneHtml,
  buildCleanShortsAssSubtitle,
} from "./src/cinema-scene-builder.mjs";

export { buildCleanShortsAssSubtitle };

const SAFE_EPISODE_RE = /^[a-z0-9][a-z0-9_-]{2,127}$/;
const DEFAULT_CHROME_PATH = process.env.CHROME_PATH || "/usr/bin/chromium";
const DEFAULT_FFMPEG_BIN = process.env.FFMPEG_BIN || "ffmpeg";
const DEFAULT_OFL_FONTS_DIR = process.env.VI_OFL_FONTS_DIR || "/usr/share/fonts/truetype/vi-ofl";
const DEFAULT_BUNDLES_DIR = process.env.VI_RENDER_BUNDLES_DIR || "/data/render-bundles";
const DEFAULT_OUT_DIR = process.env.VI_RENDER_OUT_DIR || "/data/render-out";
const DEFAULT_XFADE_SEC = 0.18;
const CINEMA_TRANSITIONS = ["fade", "wipeleft", "smoothup"];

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

/**
 * Backward-compatible entrypoint now powered strictly by the U35 zero-slideshow Cinema Scene Builder.
 */
export function buildOfflineBeatSceneHtml({
  beat,
  job,
  beatIndex = 0,
  totalBeats = 12,
  blenderImageDataUri = null,
  bgDataUri = null,
  omitSubtitle = false,
}) {
  return buildCinemaBeatSceneHtml({
    beat,
    job,
    beatIndex,
    totalBeats,
    blenderImageDataUri,
    bgDataUri,
    omitSubtitle,
  });
}

function formatAssTime(ms) {
  const clamped = Math.max(0, Math.round(Number(ms) || 0));
  const cs = Math.floor((clamped % 1000) / 10);
  const totalSec = Math.floor(clamped / 1000);
  const sec = totalSec % 60;
  const min = Math.floor(totalSec / 60) % 60;
  const hr = Math.floor(totalSec / 3600);
  return `${hr}:${String(min).padStart(2, "0")}:${String(sec).padStart(2, "0")}.${String(cs).padStart(2, "0")}`;
}

function escapeAssText(raw) {
  return String(raw ?? "")
    .replaceAll("\\", "\\\\")
    .replaceAll("{", "\\{")
    .replaceAll("}", "\\}")
    .replace(/\r?\n/g, " ")
    .trim();
}

function escapeFfmpegFilterPath(filePath) {
  return String(filePath).replaceAll("\\", "\\\\").replaceAll(":", "\\:").replaceAll("'", "\\'");
}

/**
 * Generate offline word-synced ASS karaoke/highlight subtitles strictly inside 9:16 safe zone.
 * Vertical (`1080x1920`): `Alignment=2`, `MarginV=720` places baseline at `y = 1920 - 720 = 1200 <= 1248`,
 * `MarginL=120`, `MarginR=192` keeps text strictly within `x in [120, 888]`.
 */
export function buildWordSyncedAssSubtitle(beats, width = 1080, height = 1920) {
  const isVertical = height > width;
  const fontSize = isVertical ? 58 : 48;
  const marginV = isVertical ? Math.max(672, height - 1200) : 92;
  const marginL = isVertical ? 120 : 140;
  const marginR = isVertical ? 192 : 140;

  const lines = [
    "[Script Info]",
    "ScriptType: v4.00+",
    `PlayResX: ${width}`,
    `PlayResY: ${height}`,
    "ScaledBorderAndShadow: yes",
    "WrapStyle: 2",
    "",
    "[V4+ Styles]",
    "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
    `Style: CinemaCap,Liberation Sans,${fontSize},&H00FFFFFF,&H0000D4FF,&H00080D18,&H90020617,-1,0,0,0,100,100,0,0,1,4,2,2,${marginL},${marginR},${marginV},1`,
    "",
    "[Events]",
    "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
  ];

  let eventCount = 0;
  let fallbackCursorMs = 0;

  for (const beat of beats || []) {
    const beatDurMs = Math.max(800, Math.round(Number(beat.duration_sec || beat.target_duration_sec || 2.8) * 1000));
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

    // Group into snappy 3-word active karaoke chunks with active-word gold/cyan highlight
    const chunkSize = 3;
    for (let i = 0; i < wordEntries.length; i += chunkSize) {
      const chunk = wordEntries.slice(i, i + chunkSize);
      for (let activeIdx = 0; activeIdx < chunk.length; activeIdx += 1) {
        const w = chunk[activeIdx];
        const wStart = Number(w.start_ms ?? beatStartMs);
        const wEnd = Math.max(wStart + 50, Number(w.end_ms ?? wStart + 250));
        const styledChunk = chunk
          .map((item, j) => {
            const safeWord = escapeAssText(item.word);
            return j === activeIdx
              ? `{\\c&H0038BDF8&\\b1}${safeWord}{\\c&H00FFFFFF&}`
              : safeWord;
          })
          .join(" ");
        lines.push(
          `Dialogue: 0,${formatAssTime(wStart)},${formatAssTime(wEnd)},CinemaCap,,0,0,0,,${styledChunk}`,
        );
        eventCount += 1;
      }
    }

    fallbackCursorMs = Math.max(fallbackCursorMs + beatDurMs, beatStartMs + beatDurMs);
  }

  return { assText: `${lines.join("\n")}\n`, eventCount, marginV };
}

/**
 * Normalize an animated Blender 3D MP4 clip smoothly to 60fps CFR matching target canvas geometry.
 */
export function buildAnimatedClipNormArgs({
  videoPath,
  inputVideoPath,
  outputClipPath,
  durationSec,
  width,
  height,
  fps = 60,
  ffmpegBin = DEFAULT_FFMPEG_BIN,
}) {
  const resolvedVideoPath = videoPath || inputVideoPath;
  const safeDur = Math.max(0.8, Number(durationSec || 2.8));
  const vf =
    `scale=${width}:${height}:force_original_aspect_ratio=increase:flags=lanczos,` +
    `crop=${width}:${height},` +
    `fps=${fps},setpts=PTS-STARTPTS,vignette=angle=0.22,format=yuv420p,setsar=1`;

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
      "-stream_loop",
      "-1",
      "-i",
      resolvedVideoPath,
      "-t",
      safeDur.toFixed(3),
      "-vf",
      vf,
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

/**
 * Build bounded-thread FFmpeg args to render ONE still beat PNG into a smooth 60fps Ken Burns clip.
 * IMPORTANT: Single still image (`-i beatPng`, NO `-loop 1`) with `zoompan=d=<frames>` so FFmpeg
 * never multiplies looped frames by `d`, keeping peak RAM < 300 MB and threads < 20.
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
  const safeDur = Math.max(0.8, Number(durationSec || 2.8));
  const frames = Math.max(fps, Math.round(safeDur * fps));
  // 4 varied Hollywood camera moves across beats (push-in, pull-out, dolly drift, crane tilt)
  const moveIdx = beatIndex % 4;
  let zoomExpr = `1.0+0.08*on/${frames}`;
  let xExpr = "iw/2-(iw/zoom/2)";
  let yExpr = "ih/2-(ih/zoom/2)";
  if (moveIdx === 1) {
    zoomExpr = `1.09-0.08*on/${frames}`;
  } else if (moveIdx === 2) {
    zoomExpr = `1.08`;
    xExpr = `(iw-iw/zoom)*on/${frames}`;
    yExpr = "ih/2-(ih/zoom/2)";
  } else if (moveIdx === 3) {
    zoomExpr = `1.08`;
    xExpr = "iw/2-(iw/zoom/2)";
    yExpr = `(ih-ih/zoom)*(1-on/${frames})`;
  }
  const vf =
    `scale=${width}:${height}:force_original_aspect_ratio=increase:flags=lanczos,` +
    `crop=${width}:${height},` +
    `zoompan=z='${zoomExpr}':x='${xExpr}':y='${yExpr}':d=${frames}:s=${width}x${height}:fps=${fps},` +
    `vignette=angle=0.22,format=yuv420p,setsar=1`;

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
 * Build lightweight bounded-thread FFmpeg args to xfade pre-rendered beat clips with pre-mixed
 * CC0 Foley/Score `mixed_master.wav` (ZERO 110 Hz sine hum!) into the 60fps CFR master MP4.
 */
export function buildClipsCompositeArgs({
  clipPaths,
  clipDurations,
  narrationWavPath,
  masterMp4Path,
  fps = 60,
  xfadeSec = DEFAULT_XFADE_SEC,
  audioAlreadyMastered = false,
  assSubtitlePath = null,
  fontsDir = null,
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
    runningOffset += Math.max(0.3, clipDurations[i - 1] - xfadeSec);
    const nextLabel = `vx${i}`;
    const transition = CINEMA_TRANSITIONS[(i - 1) % CINEMA_TRANSITIONS.length];
    filterLines.push(
      `[${currentVideo}][v${i}]xfade=transition=${transition}:duration=${xfadeSec.toFixed(2)}:offset=${runningOffset.toFixed(3)}[${nextLabel}]`,
    );
    currentVideo = nextLabel;
  }

  if (assSubtitlePath) {
    const escapedAss = escapeFfmpegFilterPath(assSubtitlePath);
    const assFilter = fontsDir
      ? `ass='${escapedAss}':fontsdir='${escapeFfmpegFilterPath(fontsDir)}'`
      : `ass='${escapedAss}'`;
    filterLines.push(`[${currentVideo}]${assFilter},format=yuv420p[vsub]`);
    currentVideo = "vsub";
  }

  // Clean audio bus — uses pre-mixed CC0 Foley/Score WAV or masters voice cleanly (ZERO sine hum!)
  if (audioAlreadyMastered) {
    filterLines.push(`[${audioInputIdx}:a]aformat=sample_rates=48000:channel_layouts=stereo[aout]`);
  } else {
    filterLines.push(
      `[${audioInputIdx}:a]aformat=sample_rates=48000:channel_layouts=stereo,` +
        `loudnorm=I=-14:TP=-1.2:LRA=11[aout]`,
    );
  }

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
 * Single-pass bounded-thread FFmpeg composite args (single still `-i` per beat, zero `-loop 1`,
 * zero 110 Hz sine hum).
 */
export function buildMasterCompositeArgs({
  beatPngs,
  beatDurations,
  narrationWavPath,
  masterMp4Path,
  width,
  height,
  fps = 60,
  audioAlreadyMastered = false,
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

  for (let i = 0; i < beatPngs.length; i += 1) {
    args.push("-i", beatPngs[i]);
  }
  const audioInputIdx = beatPngs.length;
  args.push("-i", narrationWavPath);

  const filterLines = [];
  for (let i = 0; i < beatPngs.length; i += 1) {
    const clipDur = i < beatPngs.length - 1 ? beatDurations[i] + xfadeDur : beatDurations[i];
    const frames = Math.max(fps, Math.round(clipDur * fps));
    const zoomDir = i % 2 === 0 ? `1.0+0.06*on/${frames}` : `1.06-0.06*on/${frames}`;
    filterLines.push(
      `[${i}:v]scale=${width}:${height}:force_original_aspect_ratio=increase,` +
        `crop=${width}:${height},` +
        `zoompan=z='${zoomDir}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=${frames}:s=${width}x${height}:fps=${fps},` +
        `vignette=angle=0.22,format=yuv420p,setsar=1[v${i}]`,
    );
  }

  let currentVideo = "v0";
  let runningOffset = 0;
  for (let i = 1; i < beatPngs.length; i += 1) {
    runningOffset += Math.max(0.3, beatDurations[i - 1] - xfadeDur);
    const nextLabel = `vx${i}`;
    const transition = CINEMA_TRANSITIONS[(i - 1) % CINEMA_TRANSITIONS.length];
    filterLines.push(
      `[${currentVideo}][v${i}]xfade=transition=${transition}:duration=${xfadeDur.toFixed(2)}:offset=${runningOffset.toFixed(3)}[${nextLabel}]`,
    );
    currentVideo = nextLabel;
  }

  if (audioAlreadyMastered) {
    filterLines.push(`[${audioInputIdx}:a]aformat=sample_rates=48000:channel_layouts=stereo[aout]`);
  } else {
    filterLines.push(
      `[${audioInputIdx}:a]aformat=sample_rates=48000:channel_layouts=stereo,` +
        `loudnorm=I=-14:TP=-1.2:LRA=11[aout]`,
    );
  }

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

  // Sample 6 evenly spaced beats across the full story for a clean 3x2 contact sheet
  const sheetInputs = [];
  for (let i = 0; i < 6; i += 1) {
    const idx =
      beatPngs.length <= 6
        ? Math.min(i, beatPngs.length - 1)
        : Math.min(beatPngs.length - 1, Math.round((i * (beatPngs.length - 1)) / 5));
    sheetInputs.push(beatPngs[idx]);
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

function readConfinedImageDataUri(baseDir, relPath) {
  if (!relPath) {
    return null;
  }
  const abs = path.resolve(baseDir, String(relPath));
  if (!abs.startsWith(path.resolve(baseDir)) || !fs.existsSync(abs)) {
    return null;
  }
  const ext = path.extname(abs).toLowerCase();
  const mime = ext === ".jpg" || ext === ".jpeg" ? "image/jpeg" : "image/png";
  return `data:${mime};base64,${fs.readFileSync(abs).toString("base64")}`;
}

function resolveConfinedAssetPath(baseDir, relPath) {
  if (!relPath) {
    return null;
  }
  const abs = path.resolve(baseDir, String(relPath));
  if (!abs.startsWith(path.resolve(baseDir)) || !fs.existsSync(abs)) {
    return null;
  }
  return abs;
}

function hasFfmpegAssFilter(ffmpegBin) {
  try {
    const out = execFileSync(ffmpegBin, ["-hide_banner", "-filters"], {
      encoding: "utf8",
      stdio: ["ignore", "pipe", "pipe"],
      timeout: 10_000,
    });
    return /\bass\b/.test(out);
  } catch {
    return false;
  }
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

  // Prefer pre-mixed CC0 Foley/Score `mixed_master.wav` when present
  const mixedCandidate = path.join(bundleDir, "mixed_master.wav");
  const requestedAudio = path.join(bundleDir, String(job.audio_wav || "narration.wav"));
  const useMixedMaster =
    fs.existsSync(mixedCandidate) &&
    (String(job.audio_wav || "").includes("mixed_master") || !fs.existsSync(requestedAudio));
  const audioWavPath = useMixedMaster ? mixedCandidate : requestedAudio;
  const audioAlreadyMastered = Boolean(
    job.audio_already_mastered || path.basename(audioWavPath) === "mixed_master.wav",
  );
  if (!fs.existsSync(audioWavPath)) {
    throw new Error(`Missing audio track in bundle: ${audioWavPath}`);
  }

  const epOutDir = path.join(outRoot, episodeId);
  fs.mkdirSync(epOutDir, { recursive: true });

  const workDir = fs.mkdtempSync(path.join(os.tmpdir(), `vi-render-${episodeId}-`));
  try {
    const studioStyle = String(job.studio_style || "auto_mix").trim().toLowerCase();
    const isStage3dStyle =
      studioStyle === "explainer_3d" || studioStyle === "character_story_3d";
    const captionStyle = String(
      job.caption_style || (isStage3dStyle ? "shorts_clean" : "karaoke_gold"),
    )
      .trim()
      .toLowerCase();
    const oflFontsDir = fs.existsSync(DEFAULT_OFL_FONTS_DIR) ? DEFAULT_OFL_FONTS_DIR : null;
    const requestedCaptionFont =
      typeof job.caption_font === "string" && job.caption_font.trim()
        ? job.caption_font.trim()
        : null;
    const captionFont = requestedCaptionFont || (oflFontsDir ? null : "DejaVu Sans");
    const captionWordsPerChunk =
      Number.isFinite(Number(job.caption_words_per_chunk)) &&
      Number(job.caption_words_per_chunk) >= 1
        ? Number(job.caption_words_per_chunk)
        : null;

    const hasWordTimestamps = beats.some(
      (b) => Array.isArray(b.word_timestamps) && b.word_timestamps.length > 0,
    );
    const hasCaptionText = beats.some(
      (b) => String(b.narration || b.on_screen_caption || "").trim().length > 0,
    );
    const canBurnAss =
      (hasWordTimestamps || (captionStyle === "shorts_clean" && hasCaptionText)) &&
      hasFfmpegAssFilter(ffmpegBin);
    let assSubtitlePath = null;
    if (canBurnAss) {
      const generated =
        captionStyle === "shorts_clean"
          ? buildCleanShortsAssSubtitle(beats, {
              width,
              height,
              studioStyle,
              captionFont,
              captionWordsPerChunk,
            })
          : buildWordSyncedAssSubtitle(beats, width, height);
      if (generated.eventCount > 0) {
        assSubtitlePath = path.join(workDir, "captions.ass");
        fs.writeFileSync(assSubtitlePath, generated.assText, "utf8");
      }
    }

    const beatPngs = [];
    const beatVideoInputs = [];
    const beatDurations = [];
    let blenderShotsUsed = 0;
    let animatedBlenderClipsUsed = 0;

    for (let i = 0; i < beats.length; i += 1) {
      const beat = beats[i];
      const blenderVideoAbs = resolveConfinedAssetPath(bundleDir, beat.blender_video_path);
      const blenderImageAbs = resolveConfinedAssetPath(bundleDir, beat.blender_media_path);
      const blenderImageDataUri = readConfinedImageDataUri(bundleDir, beat.blender_media_path);
      if (blenderVideoAbs || blenderImageDataUri) {
        blenderShotsUsed += 1;
      }
      if (blenderVideoAbs) {
        animatedBlenderClipsUsed += 1;
      }

      const pngPath = path.join(workDir, `beat_${i}.png`);
      if (blenderVideoAbs) {
        // Pure 3D animated shot: extract midpoint/still preview cleanly without Chromium slide plate
        if (blenderImageAbs) {
          fs.copyFileSync(blenderImageAbs, pngPath);
        } else {
          execFileSync(
            ffmpegBin,
            [
              "-hide_banner",
              "-loglevel",
              "error",
              "-y",
              "-threads",
              "2",
              "-i",
              blenderVideoAbs,
              "-frames:v",
              "1",
              pngPath,
            ],
            { stdio: "pipe", timeout: 30_000 },
          );
        }
      } else {
        const bgDataUri = blenderImageDataUri
          ? null
          : readConfinedImageDataUri(bundleDir, beat.bg_image);

        // Omit baked HTML subtitle whenever ASS captions will be burned (zero double captions!)
        const html = buildCinemaBeatSceneHtml({
          beat,
          job,
          beatIndex: i,
          totalBeats: beats.length,
          blenderImageDataUri,
          bgDataUri,
          omitSubtitle: Boolean(assSubtitlePath),
        });
        const htmlPath = path.join(workDir, `beat_${i}.html`);
        fs.writeFileSync(htmlPath, html, "utf8");

        if (fs.existsSync(chromePath)) {
          renderHtmlToPng({ htmlPath, pngPath, width, height, chromePath });
        } else if (blenderImageAbs) {
          fs.copyFileSync(blenderImageAbs, pngPath);
        } else if (beat.bg_image && fs.existsSync(path.join(bundleDir, String(beat.bg_image)))) {
          fs.copyFileSync(path.join(bundleDir, String(beat.bg_image)), pngPath);
        } else {
          throw new Error(`Chromium binary missing at ${chromePath}`);
        }
      }

      beatPngs.push(pngPath);
      beatVideoInputs.push(blenderVideoAbs);
      beatDurations.push(Math.max(0.8, Number(beat.duration_sec || beat.target_duration_sec || 2.8)));
    }

    const masterMp4Path = path.join(epOutDir, `${variantPrefix}_master.mp4`);
    const proxyMp4Path = path.join(epOutDir, `${variantPrefix}_proxy.mp4`);

    // Render each beat sequentially into bounded-thread CFR clips (100% animated 3D MP4 when present)
    const clipPaths = [];
    const clipDurations = [];
    for (let i = 0; i < beatPngs.length; i += 1) {
      const clipDur =
        i < beatPngs.length - 1 ? beatDurations[i] + DEFAULT_XFADE_SEC : beatDurations[i];
      const clipPath = path.join(workDir, `clip_${i}.mp4`);
      const clipCmd = beatVideoInputs[i]
        ? buildAnimatedClipNormArgs({
            videoPath: beatVideoInputs[i],
            outputClipPath: clipPath,
            durationSec: clipDur,
            width,
            height,
            fps,
            ffmpegBin,
          })
        : buildBeatClipArgs({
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

    let wordSyncedCaptionsBurned = false;
    try {
      const compositeCmd = buildClipsCompositeArgs({
        clipPaths,
        clipDurations,
        narrationWavPath: audioWavPath,
        masterMp4Path,
        fps,
        xfadeSec: DEFAULT_XFADE_SEC,
        audioAlreadyMastered,
        assSubtitlePath,
        fontsDir: oflFontsDir,
        ffmpegBin,
      });
      execFileSync(compositeCmd.command, compositeCmd.args, { stdio: "pipe", timeout: 180_000 });
      wordSyncedCaptionsBurned = Boolean(assSubtitlePath);
    } catch (err) {
      if (!assSubtitlePath) {
        throw err;
      }
      // Graceful fallback if libass/fontconfig fails inside container
      const fallbackCmd = buildClipsCompositeArgs({
        clipPaths,
        clipDurations,
        narrationWavPath: audioWavPath,
        masterMp4Path,
        fps,
        xfadeSec: DEFAULT_XFADE_SEC,
        audioAlreadyMastered,
        assSubtitlePath: null,
        ffmpegBin,
      });
      execFileSync(fallbackCmd.command, fallbackCmd.args, { stdio: "pipe", timeout: 180_000 });
    }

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
      schema_version: "2.2",
      status: "ok",
      episode_id: episodeId,
      studio_style: studioStyle,
      caption_style: captionStyle,
      variant_prefix: variantPrefix,
      width,
      height,
      fps,
      duration_sec: totalDurationSec,
      blender_shots_used: blenderShotsUsed,
      animated_blender_clips_used: animatedBlenderClipsUsed,
      word_synced_captions_burned: wordSyncedCaptionsBurned,
      audio_already_mastered: audioAlreadyMastered,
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
          studio_style: res.studio_style,
          blender_shots_used: res.blender_shots_used,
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
        schema_version: "2.0",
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
