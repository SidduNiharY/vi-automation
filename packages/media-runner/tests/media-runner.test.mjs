import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import {
  assertNode22Compatible,
  assertVsec39SafeArgs,
  buildArchifyInvocation,
  buildHyperframesInvocation,
  buildNode22Env,
  validateAudioRequestVsec39,
} from "../src/runtime.mjs";
import {
  synthDataPulse,
  synthEditorialPulseBgm,
  synthImpactSub,
  synthWhooshTransition,
} from "../src/procedural-audio.mjs";
import {
  SPRING_EASE,
  STUDIO_V2_FPS,
  buildContinuousMicroMotionRig,
  buildSpringCaptionCues,
  quantizeToCfrFrame,
  renderGsapV2TimelineScript,
} from "../src/v2-timeline.mjs";
import {
  EDITORIAL_UI_FRAME_IDS,
  listEditorialUiFrames,
  renderEditorialUiFrame,
} from "../components/editorial-ui-frames.mjs";
import {
  analyzeAlphaMatteEdges,
  analyzeLoopSeam,
  runOilMotionProductionGate,
} from "../src/oil-motion-qa.mjs";
import {
  STUDIO_STYLES,
  buildCinemaBeatSceneHtml,
  buildCleanShortsAssSubtitle,
} from "../src/cinema-scene-builder.mjs";
import {
  buildAnimatedClipNormArgs,
  buildBeatClipArgs,
  buildClipsCompositeArgs,
  buildMasterCompositeArgs,
  buildOfflineBeatSceneHtml,
  buildReviewProxyArgs,
  buildWordSyncedAssSubtitle,
} from "../render-worker.mjs";
import "../assets/vendor/d3-geo-topojson.js";

const VID3Geo = globalThis.VID3Geo;

const PKG_ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");

test("enforces Node.js >= 22.19.0 and rejects v20.19.6", () => {
  assert.deepEqual(assertNode22Compatible("v22.21.1"), { major: 22, minor: 21, patch: 1 });
  assert.throws(() => assertNode22Compatible("v20.19.6"), /requires Node\.js >= 22\.19\.0/);
  assert.throws(() => assertNode22Compatible("22.18.0"), /requires Node\.js >= 22\.19\.0/);
});

test("prepends Node 22 bin directory ahead of legacy PATH entries", () => {
  const env = buildNode22Env("/Users/siddumanju/.nvm/versions/node/v22.21.1/bin/node", {
    PATH: "/Users/siddumanju/.nvm/versions/node/v20.19.6/bin:/usr/bin",
  });
  assert.equal(env.PATH.split(":")[0], "/Users/siddumanju/.nvm/versions/node/v22.21.1/bin");
  assert.equal(env.VI_ALLOW_CLOUD_AI, "false");
  assert.equal(env.HF_HUB_OFFLINE, "1");
});

test("VSEC-39 blocks musicgen-small fallback, OmniVoice, Pixabay, and unapproved cloud TTS", () => {
  assert.throws(
    () => validateAudioRequestVsec39({ lines: [{ id: "a", text: "hi" }], bgm: { mode: "generate" } }),
    /MusicGen Fallback Block/,
  );
  assert.throws(
    () => validateAudioRequestVsec39({ provider: "omnivoice", bgm: { mode: "none" } }),
    /VSEC-39 Commercial License Block/,
  );
  assert.throws(
    () => assertVsec39SafeArgs(["render", "--bgm", "pixabay-audio-track.mp3"]),
    /VSEC-39 Commercial License Block/,
  );
  assert.throws(
    () => validateAudioRequestVsec39({ provider: "gemini", bgm: { mode: "none" } }),
    /VSEC-28 CloudAIDisabledError/,
  );
  assert.equal(
    validateAudioRequestVsec39({
      provider: "kokoro",
      voice: "am_michael",
      lines: [{ id: "b1", text: "Zero trust sandboxes." }],
      bgm: { mode: "none" },
    }),
    true,
  );
});

test("builds pinned plugin CLI invocations for HyperFrames and Archify", () => {
  const hf = buildHyperframesInvocation(["check", ".", "--json", "--strict"]);
  assert.match(hf.command, /v22\.21\.1\/bin\/node$/);
  assert.match(hf.args[0], /plugin-cli\.mjs$/);

  const arch = buildArchifyInvocation(["story", "validate", "spec.json"]);
  assert.match(arch.command, /v22\.21\.1\/bin\/node$/);
  assert.match(arch.args[0], /archify\.mjs$/);
});

test("verifies offline SIL OFL-1.1 font bundle SHA-256 integrity and zero external URLs", () => {
  const manifest = JSON.parse(
    readFileSync(join(PKG_ROOT, "assets/fonts/FONT_MANIFEST.json"), "utf8"),
  );
  assert.equal(manifest.network_fetch_required, false);
  assert.ok(manifest.fonts.length >= 12);

  for (const entry of manifest.fonts) {
    assert.equal(entry.license_code, "OFL-1.1");
    assert.equal(entry.commercial_cleared, true);
    const fontPath = join(PKG_ROOT, "assets/fonts", entry.file);
    assert.ok(existsSync(fontPath), `Missing font binary: ${fontPath}`);
    const digest = createHash("sha256").update(readFileSync(fontPath)).digest("hex");
    assert.equal(digest, entry.sha256, `SHA-256 mismatch for ${entry.file}`);
  }

  const css = readFileSync(join(PKG_ROOT, "assets/fonts/fonts.css"), "utf8");
  assert.doesNotMatch(css, /https?:\/\//i);
});

test("decodes offline Natural Earth TopoJSON and projects geodesic routes (U1)", () => {
  const topo = JSON.parse(
    readFileSync(join(PKG_ROOT, "assets/geo/natural-earth-110m-simplified.topo.json"), "utf8"),
  );
  const fc = VID3Geo.topoFeature(topo, "land");
  assert.equal(fc.type, "FeatureCollection");
  assert.ok(fc.features.length >= 8);

  const proj = VID3Geo.geoNaturalEarth1().scale(240).translate([540, 960]);
  const pathGen = VID3Geo.geoPath(proj);
  const svgPath = pathGen(fc);
  assert.match(svgPath, /^M[\d.,-]+L/);

  const route = VID3Geo.buildGeodesicLineString([-122.4, 37.8], [77.6, 13.0], 32);
  assert.equal(route.coordinates.length, 33);
  assert.match(pathGen(route), /^M[\d.,-]+L/);
});

test("verifies U4 channel look presets align with config/profiles/*.yaml preset keys", () => {
  const looks = JSON.parse(readFileSync(join(PKG_ROOT, "presets/channel-looks.json"), "utf8"));
  for (const requiredKey of ["cobalt-studio", "warm-archival", "amber-cinema", "neutral-studio"]) {
    assert.ok(looks.presets[requiredKey], `Missing U4 preset: ${requiredKey}`);
  }
});

test("synthesizes deterministic 48 kHz stereo WAV foley and editorial underscore (VSEC-39 ORIGINAL)", () => {
  const tmp = mkdtempSync(join(tmpdir(), "vi-audio-test-"));
  try {
    const sub = synthImpactSub(join(tmp, "impact.wav"), 0.3);
    const sub2 = synthImpactSub(join(tmp, "impact2.wav"), 0.3);
    assert.equal(sub.sha256, sub2.sha256); // 100% deterministic
    assert.equal(sub.license_code, "ORIGINAL");

    const whoosh = synthWhooshTransition(join(tmp, "whoosh.wav"), 0.3);
    const pulse = synthDataPulse(join(tmp, "pulse.wav"), 0.15);
    const bgm = synthEditorialPulseBgm(join(tmp, "bgm.wav"), { durationS: 1.0, bpm: 108 });
    assert.ok(whoosh.bytes > 44 && pulse.bytes > 44 && bgm.bytes > 190000);
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
});

test("validates U13 curated registry-ui-kit.json manifest and 3-layer depth presets", () => {
  const kit = JSON.parse(readFileSync(join(PKG_ROOT, "presets/registry-ui-kit.json"), "utf8"));
  assert.equal(kit.network_fetch_required, false);
  assert.ok(kit.three_layer_depth_presets.hero_cutout_magazine);
  assert.equal(kit.three_layer_depth_presets.hero_cutout_magazine.continuous_motion_coverage, 1.0);

  for (const requiredBlock of [
    "frame-macos-notification",
    "frame-data-chart-nyt",
    "social-x-post-card",
    "bar-chart-race",
    "caption-clip-wipe",
    "caption-editorial-emphasis",
  ]) {
    assert.ok(kit.blocks[requiredBlock], `Missing curated UI block: ${requiredBlock}`);
    assert.equal(kit.blocks[requiredBlock].license_code, "Apache-2.0");
    assert.equal(kit.blocks[requiredBlock].safe_zone_compatible, true);
  }
});

test("builds 60fps CFR spring-eased captions and 100%-coverage continuous motion rigs (U12/U17)", () => {
  assert.equal(STUDIO_V2_FPS, 60);
  assert.equal(quantizeToCfrFrame(1.008, 60), 1.0);

  const cues = buildSpringCaptionCues(
    [
      { id: "w0", word: "Zero", start_s: 0.12, end_s: 0.35, emphasis: true },
      { id: "w1", word: "trust", start_s: 0.36, end_s: 0.62, emphasis: false },
    ],
    { captionY: 1140 },
  );
  assert.equal(cues.length, 2);
  assert.equal(cues[0].ease, SPRING_EASE);
  assert.equal(cues[0].to.scale, 1.12);
  assert.equal(cues[1].to.scale, 1.05);

  assert.throws(
    () => buildSpringCaptionCues([{ word: "bad", start_s: 0, end_s: 0.2 }], { captionY: 1400 }),
    /violates 9:16 safe zone/,
  );

  const rig = buildContinuousMicroMotionRig("b01", {
    durationS: 3.5,
    cameraMotion: "slow_push_in",
  });
  assert.equal(rig.fps, 60);
  assert.equal(rig.totalFrames, 210);
  assert.equal(rig.continuousMotionCoverage, 1.0);
  assert.ok(rig.tweens.some((t) => t.duration === 3.5 && t.target === "#b01-bg"));

  const script = renderGsapV2TimelineScript("scene-b01", rig, cues);
  assert.match(script, /back\.out\(1\.7\)/);
  assert.match(script, /window\.__timelines\["scene-b01"\] = tl/);
});

test("renders all 11 offline open-design editorial UI frames with zero CDN URLs and XSS escaping", () => {
  const frames = listEditorialUiFrames();
  assert.equal(frames.length, 11);
  assert.equal(EDITORIAL_UI_FRAME_IDS.length, 11);

  for (const frameId of EDITORIAL_UI_FRAME_IDS) {
    const rendered = renderEditorialUiFrame(frameId, {
      title: "<script>alert(1)</script> Safe Title",
      headline: "Benchmark <b>Check</b>",
      text: "Zero external requests",
    });
    assert.equal(rendered.frameId, frameId);
    assert.equal(rendered.networkFetchRequired, false);
    assert.equal(rendered.safeZoneCompatible, true);
    assert.doesNotMatch(rendered.documentHtml, /https?:\/\//i);
    assert.doesNotMatch(rendered.documentHtml, /<script>alert\(1\)<\/script>/);
    assert.match(rendered.script, /gsap\.timeline\(\{ paused: true \}\)/);
    assert.match(rendered.script, /window\.__timelines\[/);
  }

  assert.throws(() => renderEditorialUiFrame("unknown-frame"), /Unsupported editorial UI frame/);
});

test("validates curated motion-lab-20.json MIT catalog for offline 60fps HyperFrames", () => {
  const catalog = JSON.parse(readFileSync(join(PKG_ROOT, "presets/motion-lab-20.json"), "utf8"));
  assert.equal(catalog.license_code, "MIT");
  assert.equal(catalog.commercial_cleared, true);
  assert.equal(catalog.network_fetch_required, false);
  assert.equal(catalog.fps, 60);
  assert.equal(catalog.presets.length, 20);

  const ids = new Set();
  for (const preset of catalog.presets) {
    assert.equal(preset.license_code, "MIT");
    assert.equal(preset.safe_zone_compatible, true);
    assert.ok(preset.duration_s > 0);
    assert.ok(preset.gsap_vars?.from && preset.gsap_vars?.to);
    assert.ok(!ids.has(preset.id), `Duplicate preset id: ${preset.id}`);
    ids.add(preset.id);
  }
});

test("verifies oil-motion-qa seamless loop seam and alpha-matte edge checks", () => {
  const w = 8;
  const h = 8;
  const solidA = new Uint8Array(w * h * 4);
  const solidB = new Uint8Array(w * h * 4);
  const jarring = new Uint8Array(w * h * 4);

  for (let i = 0; i < w * h * 4; i += 4) {
    solidA[i] = 20;
    solidA[i + 1] = 40;
    solidA[i + 2] = 80;
    solidA[i + 3] = 255;

    solidB[i] = 22;
    solidB[i + 1] = 41;
    solidB[i + 2] = 79;
    solidB[i + 3] = 255;

    jarring[i] = 240;
    jarring[i + 1] = 230;
    jarring[i + 2] = 220;
    jarring[i + 3] = 255;
  }

  const goodSeam = analyzeLoopSeam(solidA, solidB, w, h);
  assert.equal(goodSeam.isSeamless, true);
  assert.equal(goodSeam.cleanupAction, "pass");

  const badSeam = analyzeLoopSeam(solidA, jarring, w, h);
  assert.equal(badSeam.isSeamless, false);
  assert.equal(badSeam.cleanupAction, "trim_tail_frames");
  assert.ok(badSeam.recommendedCrossfadeFrames > 0);

  // Clean centered alpha cutout (transparent border, clean dark-edged subject in interior)
  const cleanCutout = new Uint8Array(w * h * 4);
  for (let y = 2; y <= 5; y += 1) {
    for (let x = 2; x <= 5; x += 1) {
      const idx = (y * w + x) * 4;
      cleanCutout[idx] = 40;
      cleanCutout[idx + 1] = 60;
      cleanCutout[idx + 2] = 90;
      cleanCutout[idx + 3] = 255;
    }
  }
  const cleanEdges = analyzeAlphaMatteEdges(cleanCutout, w, h);
  assert.equal(cleanEdges.edgeClean, true);
  assert.deepEqual(cleanEdges.defects, []);

  // Halo-contaminated cutout (bright white semi-transparent fringe + opaque border bleed)
  const dirtyCutout = new Uint8Array(w * h * 4);
  for (let y = 0; y < h; y += 1) {
    for (let x = 0; x < w; x += 1) {
      const idx = (y * w + x) * 4;
      dirtyCutout[idx] = 250;
      dirtyCutout[idx + 1] = 250;
      dirtyCutout[idx + 2] = 250;
      dirtyCutout[idx + 3] = y === 0 || x === 0 ? 120 : 255;
    }
  }
  const dirtyEdges = analyzeAlphaMatteEdges(dirtyCutout, w, h);
  assert.equal(dirtyEdges.edgeClean, false);
  assert.ok(dirtyEdges.defects.length >= 2);

  const gatePass = runOilMotionProductionGate({
    firstFrameRgba: solidA,
    lastFrameRgba: solidB,
    foregroundRgba: cleanCutout,
    width: w,
    height: h,
  });
  assert.equal(gatePass.passed, true);

  const gateFail = runOilMotionProductionGate({
    firstFrameRgba: solidA,
    lastFrameRgba: jarring,
    foregroundRgba: dirtyCutout,
    width: w,
    height: h,
  });
  assert.equal(gateFail.passed, false);
  assert.ok(gateFail.recommendations.length >= 2);
});

test("render-worker builds zero-slideshow cinema HTML and bounded-thread 60fps FFmpeg args (U35)", () => {
  // All 4 YouTube studio styles + auto_mix render full-bleed illustrated art with zero CDN URLs
  for (const style of STUDIO_STYLES) {
    const html = buildCinemaBeatSceneHtml({
      beat: {
        beat_id: "beat-01",
        act: "hook",
        speaker_id: "narrator",
        narration: "Zero external fonts or CDN scripts allowed.",
        on_screen_caption: "ZERO SLIDESHOW CINEMA",
        accent_color: "#38bdf8",
        scene_3d: { primary_prop: "cutaway_chamber" },
      },
      job: {
        episode_id: "ep-20261231-12345678",
        title: "Offline Cinema Renderer Test",
        studio_style: style,
        width: 1080,
        height: 1920,
      },
      beatIndex: 0,
      totalBeats: 12,
    });
    assert.doesNotMatch(html, /https?:\/\//i);
    assert.match(html, /Liberation Sans/);
    assert.match(html, /data-safe-zone="shorts"/);
    assert.match(html, /<svg class="scene-art"/);
    assert.doesNotMatch(html, /vi-ui-card/);
  }

  // Real Blender 3D render uses full-bleed image plate + clean subtitle only (zero card chrome)
  const blenderHtml = buildOfflineBeatSceneHtml({
    beat: {
      beat_id: "beat-02",
      narration: "Inside the chamber, pressure spikes instantly.",
      on_screen_caption: "PRESSURE SPIKES INSTANTLY",
    },
    job: {
      episode_id: "ep-20261231-12345678",
      studio_style: "zack_3d",
      width: 1080,
      height: 1920,
    },
    beatIndex: 1,
    totalBeats: 12,
    blenderImageDataUri: "data:image/png;base64,iVBORw0KGgo=",
  });
  assert.match(blenderHtml, /data-has-blender="true"/);
  assert.match(blenderHtml, /<img class="cinema-plate" src="data:image\/png;base64,/);
  assert.doesNotMatch(blenderHtml, /<svg class="scene-art"/);

  const masterCmd = buildMasterCompositeArgs({
    beatPngs: ["/tmp/b0.png", "/tmp/b1.png"],
    beatDurations: [2.8, 3.0],
    narrationWavPath: "/tmp/mixed_master.wav",
    masterMp4Path: "/tmp/short_9x16_master.mp4",
    width: 1080,
    height: 1920,
    fps: 60,
    audioAlreadyMastered: true,
  });
  assert.ok(masterCmd.args.includes("-threads") && masterCmd.args[masterCmd.args.indexOf("-threads") + 1] === "2");
  assert.ok(masterCmd.args.includes("-filter_threads") && masterCmd.args[masterCmd.args.indexOf("-filter_threads") + 1] === "1");
  assert.ok(masterCmd.args.includes("-filter_complex_threads") && masterCmd.args[masterCmd.args.indexOf("-filter_complex_threads") + 1] === "1");
  // NEVER combine -loop 1 with zoompan=d= and NEVER emit 110 Hz sine hum!
  assert.equal(masterCmd.args.includes("-loop"), false);
  assert.ok(masterCmd.args.includes("-r") && masterCmd.args.includes("60"));
  assert.ok(masterCmd.args.includes("cfr"));
  assert.ok(masterCmd.args.includes("+faststart"));
  assert.ok(masterCmd.args.includes("-map_metadata"));
  const filterIdx = masterCmd.args.indexOf("-filter_complex");
  assert.match(masterCmd.args[filterIdx + 1], /zoompan=/);
  assert.match(masterCmd.args[filterIdx + 1], /xfade=.*duration=0\.18/);
  assert.doesNotMatch(masterCmd.args[filterIdx + 1], /sine=frequency=110/);

  // Sequential bounded-thread beat clip + xfade composite pipeline
  const clipCmd = buildBeatClipArgs({
    beatPngPath: "/tmp/b0.png",
    outputClipPath: "/tmp/clip_0.mp4",
    durationSec: 2.98,
    beatIndex: 0,
    width: 1080,
    height: 1920,
    fps: 60,
  });
  assert.equal(clipCmd.args.includes("-loop"), false);
  assert.equal(clipCmd.args[clipCmd.args.indexOf("-threads") + 1], "2");
  assert.equal(clipCmd.args[clipCmd.args.indexOf("-filter_threads") + 1], "1");
  assert.match(clipCmd.args[clipCmd.args.indexOf("-vf") + 1], /zoompan=.*d=179/);
  assert.match(clipCmd.args[clipCmd.args.indexOf("-vf") + 1], /vignette=/);

  const clipsCompositeCmd = buildClipsCompositeArgs({
    clipPaths: ["/tmp/clip_0.mp4", "/tmp/clip_1.mp4"],
    clipDurations: [2.98, 2.8],
    narrationWavPath: "/tmp/mixed_master.wav",
    masterMp4Path: "/tmp/short_9x16_master.mp4",
    fps: 60,
    audioAlreadyMastered: true,
  });
  assert.equal(clipsCompositeCmd.args[clipsCompositeCmd.args.indexOf("-threads") + 1], "2");
  assert.equal(
    clipsCompositeCmd.args[clipsCompositeCmd.args.indexOf("-filter_complex_threads") + 1],
    "1",
  );
  const compFilter = clipsCompositeCmd.args[clipsCompositeCmd.args.indexOf("-filter_complex") + 1];
  assert.match(compFilter, /xfade=transition=fade:duration=0\.18:offset=2\.800/);
  assert.doesNotMatch(compFilter, /sine=frequency=110/);

  const proxyCmd = buildReviewProxyArgs({
    masterMp4Path: "/tmp/short_9x16_master.mp4",
    proxyMp4Path: "/tmp/short_9x16_proxy.mp4",
    width: 1080,
    height: 1920,
  });
  assert.equal(proxyCmd.args[proxyCmd.args.indexOf("-threads") + 1], "2");
  assert.equal(proxyCmd.args[proxyCmd.args.indexOf("-filter_threads") + 1], "1");
  assert.ok(proxyCmd.args.includes("+faststart"));
  assert.match(proxyCmd.args[proxyCmd.args.indexOf("-vf") + 1], /scale=720:1280/);
});

test("Phase 13 word-synced ASS karaoke captions, omitSubtitle, and animated 3D clip norm", () => {
  // 1. Word-synced ASS captions stay strictly inside 9:16 safe zone with 3-word karaoke chunks
  const ass = buildWordSyncedAssSubtitle(
    [
      {
        beat_id: "beat-01",
        narration: "One loose turbine blade shatters the core.",
        start_ms: 0,
        end_ms: 2100,
        word_timestamps: [
          { word: "One", start_ms: 0, end_ms: 280 },
          { word: "loose", start_ms: 280, end_ms: 560 },
          { word: "turbine", start_ms: 560, end_ms: 920 },
          { word: "blade", start_ms: 920, end_ms: 1240 },
          { word: "shatters", start_ms: 1240, end_ms: 1680 },
          { word: "the", start_ms: 1680, end_ms: 1840 },
          { word: "core.", start_ms: 1840, end_ms: 2100 },
        ],
      },
    ],
    1080,
    1920,
  );
  assert.ok(ass && ass.assText, "Expected ASS subtitle payload to be generated");
  assert.equal(ass.eventCount, 7);
  assert.ok(ass.marginV >= 672, `Expected MarginV >= 672 for vertical safe zone, got ${ass.marginV}`);
  assert.doesNotMatch(ass.assText, /https?:\/\//i);
  assert.match(ass.assText, /Liberation Sans/);
  // Style line enforces MarginL=120, MarginR=192, MarginV >= 672 (y <= 1248 safe zone)
  assert.match(ass.assText, /Style: CinemaCap,Liberation Sans,58,.*,120,192,720,1/);
  assert.match(ass.assText, /Dialogue: 0,0:00:00\.00,0:00:00\.28,CinemaCap,,0,0,0,,/);
  assert.match(ass.assText, /One\{\\c&H00FFFFFF&\} loose turbine/);

  // 2. omitSubtitle removes baked HTML subtitle to prevent double captions when ASS is active
  const cleanHtml = buildCinemaBeatSceneHtml({
    beat: {
      beat_id: "beat-01",
      narration: "One loose turbine blade shatters the core.",
      on_screen_caption: "TURBINE SHATTERS",
    },
    job: {
      episode_id: "ep-20261231-p13",
      studio_style: "zack_3d",
      width: 1080,
      height: 1920,
    },
    beatIndex: 0,
    totalBeats: 12,
    omitSubtitle: true,
  });
  assert.match(cleanHtml, /data-omit-subtitle="true"/);
  assert.doesNotMatch(cleanHtml, /<div class="kinetic-subtitle">/);

  // 3. Animated Blender .mp4 clip normalization to 60fps CFR bounded threads
  const animCmd = buildAnimatedClipNormArgs({
    inputVideoPath: "/tmp/beat_beat-01_3d.mp4",
    outputClipPath: "/tmp/clip_0.mp4",
    durationSec: 2.5,
    width: 1080,
    height: 1920,
    fps: 60,
  });
  assert.equal(animCmd.args[animCmd.args.indexOf("-threads") + 1], "2");
  assert.equal(animCmd.args[animCmd.args.indexOf("-filter_threads") + 1], "1");
  assert.match(animCmd.args[animCmd.args.indexOf("-vf") + 1], /fps=60/);
  assert.match(animCmd.args[animCmd.args.indexOf("-vf") + 1], /vignette=/);

  // 4. Clips composite attaches ass= filter when assSubtitlePath is supplied
  const assComposite = buildClipsCompositeArgs({
    clipPaths: ["/tmp/clip_0.mp4", "/tmp/clip_1.mp4"],
    clipDurations: [2.5, 2.5],
    narrationWavPath: "/tmp/mixed_master.wav",
    masterMp4Path: "/tmp/short_9x16_master.mp4",
    fps: 60,
    audioAlreadyMastered: true,
    assSubtitlePath: "/tmp/captions.ass",
  });
  const fc = assComposite.args[assComposite.args.indexOf("-filter_complex") + 1];
  assert.match(fc, /ass='\/tmp\/captions\.ass'/);
});

test("Phase 14 ShortsClean white outlined ASS captions (Montserrat/Rubik, MarginL/R=192, MarginV=680, zero overlap, fontsdir)", () => {
  const sampleBeats = [
    {
      beat_id: "beat-01",
      start_ms: 0,
      end_ms: 1400,
      word_timestamps: [
        { word: "Wait", start_ms: 0, end_ms: 420 },
        { word: "a", start_ms: 390, end_ms: 560 },
        { word: "second!", start_ms: 560, end_ms: 1050 },
        { word: "Look", start_ms: 1000, end_ms: 1400 },
      ],
    },
    {
      beat_id: "beat-02",
      start_ms: 1350,
      end_ms: 2100,
      word_timestamps: [
        { word: "inside", start_ms: 1350, end_ms: 1750 },
        { word: "now", start_ms: 1750, end_ms: 2100 },
      ],
    },
  ];

  // 1. explainer_3d defaults to Montserrat ExtraBold, 2 words/chunk, solid white, exact ShortsClean style
  const explainerAss = buildCleanShortsAssSubtitle(sampleBeats, {
    width: 1080,
    height: 1920,
    studioStyle: "explainer_3d",
  });
  assert.equal(explainerAss.fontName, "Montserrat ExtraBold");
  assert.equal(explainerAss.wordsPerChunk, 2);
  assert.equal(explainerAss.marginL, 192);
  assert.equal(explainerAss.marginR, 192);
  assert.equal(explainerAss.marginV, 680);
  assert.match(
    explainerAss.assText,
    /Style: ShortsClean,Montserrat ExtraBold,84,&H00FFFFFF,&H00FFFFFF,&H00000000,&H99000000,0,0,0,0,100,100,0,0,1,7\.5,3,2,192,192,680,1/,
  );
  // Zero yellow/cyan karaoke override tags
  assert.doesNotMatch(explainerAss.assText, /\{\\c&H/);

  // Verify strictly non-overlapping timestamps across every Dialogue line
  const dialogueRows = explainerAss.assText
    .split("\n")
    .filter((line) => line.startsWith("Dialogue: "));
  assert.equal(dialogueRows.length, 3);
  const toCs = (t) => {
    const [h, m, rest] = t.split(":");
    const [s, cs] = rest.split(".");
    return ((Number(h) * 3600 + Number(m) * 60 + Number(s)) * 100) + Number(cs);
  };
  let prevEnd = 0;
  for (const row of dialogueRows) {
    const parts = row.split(",");
    const startCs = toCs(parts[1]);
    const endCs = toCs(parts[2]);
    assert.ok(startCs >= prevEnd, `Overlapping Dialogue start ${startCs} < prevEnd ${prevEnd}`);
    assert.ok(endCs > startCs, `Non-positive Dialogue duration ${startCs}..${endCs}`);
    prevEnd = endCs;
  }

  // 2. character_story_3d defaults to Rubik ExtraBold, 1 word/chunk
  const storyAss = buildCleanShortsAssSubtitle(sampleBeats, {
    width: 1080,
    height: 1920,
    studioStyle: "character_story_3d",
  });
  assert.equal(storyAss.fontName, "Rubik ExtraBold");
  assert.equal(storyAss.wordsPerChunk, 1);
  assert.match(
    storyAss.assText,
    /Style: ShortsClean,Rubik ExtraBold,84,&H00FFFFFF,&H00FFFFFF,&H00000000,&H99000000,0,0,0,0,100,100,0,0,1,7\.5,3,2,192,192,680,1/,
  );
  assert.equal(storyAss.eventCount, 6);

  // 3. buildClipsCompositeArgs passes fontsdir=/usr/share/fonts/truetype/vi-ofl cleanly
  const fontsComposite = buildClipsCompositeArgs({
    clipPaths: ["/tmp/clip_0.mp4", "/tmp/clip_1.mp4"],
    clipDurations: [2.5, 2.5],
    narrationWavPath: "/tmp/mixed_master.wav",
    masterMp4Path: "/tmp/short_9x16_master.mp4",
    fps: 60,
    audioAlreadyMastered: true,
    assSubtitlePath: "/tmp/captions.ass",
    fontsDir: "/usr/share/fonts/truetype/vi-ofl",
  });
  const fcWithFonts =
    fontsComposite.args[fontsComposite.args.indexOf("-filter_complex") + 1];
  assert.match(
    fcWithFonts,
    /ass='\/tmp\/captions\.ass':fontsdir='\/usr\/share\/fonts\/truetype\/vi-ofl'/,
  );
});
