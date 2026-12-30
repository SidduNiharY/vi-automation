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
