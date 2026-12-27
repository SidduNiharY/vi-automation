/**
 * Synthesizes 100% ORIGINAL (VSEC-39 claim-free) 48 kHz WAV micro-SFX and
 * BPM-locked editorial pulse underscore for `examples/pilot-short/`.
 */

import { writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import {
  synthDataPulse,
  synthEditorialPulseBgm,
  synthImpactSub,
  synthTensionRiser,
  synthWhooshTransition,
} from "../../packages/media-runner/src/procedural-audio.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const ASSETS = join(HERE, "hyperframes", "assets");

const durationS = Number(process.argv[2] || 36.0);

const results = {
  impact_sub: synthImpactSub(join(ASSETS, "sfx", "impact-sub.wav"), 0.55),
  whoosh: synthWhooshTransition(join(ASSETS, "sfx", "whoosh.wav"), 0.42),
  data_pulse: synthDataPulse(join(ASSETS, "sfx", "data-pulse.wav"), 0.18),
  riser: synthTensionRiser(join(ASSETS, "sfx", "riser.wav"), 1.1),
  editorial_bgm: synthEditorialPulseBgm(join(ASSETS, "bgm", "editorial-pulse.wav"), {
    durationS,
    bpm: 108,
  }),
};

writeFileSync(join(HERE, "procedural_audio_manifest.json"), JSON.stringify(results, null, 2) + "\n");
console.log(JSON.stringify(results, null, 2));
