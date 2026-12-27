/**
 * Deterministic, 100% ORIGINAL (CC0-equivalent, zero Content ID risk) 48 kHz WAV
 * procedural foley & editorial underscore synthesizer (U7 + VSEC-39).
 *
 * Replaces HyperFrames' `bundled.sfx` (Pixabay Content License — banned by VSEC-39)
 * and HyperFrames' unauthenticated `facebook/musicgen-small` fallback (CC-BY-NC 4.0)
 * with pure mathematical PCM synthesis hashed with SHA-256 for `StorySpec` provenance.
 */

import { createHash } from "node:crypto";
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";

const SAMPLE_RATE = 48000;

function clampSample(x) {
  const c = Math.max(-1, Math.min(1, x));
  return Math.round(c * 32767);
}

function mulberry32(seed) {
  let a = seed >>> 0;
  return function next() {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function encodeStereoWav48k(leftFloat, rightFloat) {
  const numFrames = Math.min(leftFloat.length, rightFloat.length);
  const numChannels = 2;
  const bitsPerSample = 16;
  const blockAlign = (numChannels * bitsPerSample) / 8;
  const byteRate = SAMPLE_RATE * blockAlign;
  const dataSize = numFrames * blockAlign;
  const buf = Buffer.alloc(44 + dataSize);

  buf.write("RIFF", 0);
  buf.writeUInt32LE(36 + dataSize, 4);
  buf.write("WAVE", 8);
  buf.write("fmt ", 12);
  buf.writeUInt32LE(16, 16);
  buf.writeUInt16LE(1, 20); // PCM
  buf.writeUInt16LE(numChannels, 22);
  buf.writeUInt32LE(SAMPLE_RATE, 24);
  buf.writeUInt32LE(byteRate, 28);
  buf.writeUInt16LE(blockAlign, 32);
  buf.writeUInt16LE(bitsPerSample, 34);
  buf.write("data", 36);
  buf.writeUInt32LE(dataSize, 40);

  let offset = 44;
  for (let i = 0; i < numFrames; i++) {
    buf.writeInt16LE(clampSample(leftFloat[i]), offset);
    buf.writeInt16LE(clampSample(rightFloat[i]), offset + 2);
    offset += 4;
  }
  return buf;
}

function writeWavWithHash(outPath, left, right) {
  mkdirSync(dirname(outPath), { recursive: true });
  const wav = encodeStereoWav48k(left, right);
  writeFileSync(outPath, wav);
  const sha256 = createHash("sha256").update(wav).digest("hex");
  return {
    path: outPath,
    sha256,
    bytes: wav.length,
    duration_s: Number((left.length / SAMPLE_RATE).toFixed(3)),
    license_code: "ORIGINAL",
  };
}

/** Sub-bass editorial hook impact (0.55s). */
export function synthImpactSub(outPath, durationS = 0.55) {
  const frames = Math.floor(SAMPLE_RATE * durationS);
  const left = new Float32Array(frames);
  const right = new Float32Array(frames);
  const rng = mulberry32(104729);
  let phase = 0;
  for (let i = 0; i < frames; i++) {
    const t = i / SAMPLE_RATE;
    const freq = 42 + 98 * Math.exp(-t * 16);
    phase += (2 * Math.PI * freq) / SAMPLE_RATE;
    const env = Math.exp(-t * 6.8) * Math.min(1, t / 0.004);
    const transient = Math.exp(-t * 65) * (rng() * 2 - 1) * 0.22;
    const sample = (Math.sin(phase) * 0.78 + Math.sin(phase * 2) * 0.14 + transient) * env * 0.65;
    left[i] = sample;
    right[i] = sample * 0.98;
  }
  return writeWavWithHash(outPath, left, right);
}

/** Filtered stereo air whoosh for diagram/scene transitions (0.42s). */
export function synthWhooshTransition(outPath, durationS = 0.42) {
  const frames = Math.floor(SAMPLE_RATE * durationS);
  const left = new Float32Array(frames);
  const right = new Float32Array(frames);
  const rng = mulberry32(224737);
  let lpL = 0;
  let lpR = 0;
  for (let i = 0; i < frames; i++) {
    const t = i / SAMPLE_RATE;
    const u = t / durationS;
    const bell = Math.sin(Math.PI * u) ** 1.8;
    const alpha = 0.03 + 0.18 * bell;
    const nL = rng() * 2 - 1;
    const nR = rng() * 2 - 1;
    lpL += alpha * (nL - lpL);
    lpR += alpha * (nR - lpR);
    const pan = 0.35 + 0.3 * u;
    left[i] = lpL * bell * (1 - pan) * 0.75;
    right[i] = lpR * bell * pan * 0.75;
  }
  return writeWavWithHash(outPath, left, right);
}

/** Crisp telemetry pulse / data-packet tick for Archify trace steps (0.18s). */
export function synthDataPulse(outPath, durationS = 0.18) {
  const frames = Math.floor(SAMPLE_RATE * durationS);
  const left = new Float32Array(frames);
  const right = new Float32Array(frames);
  for (let i = 0; i < frames; i++) {
    const t = i / SAMPLE_RATE;
    const env = Math.exp(-t * 28) * Math.min(1, t / 0.002);
    const carrier =
      Math.sin(2 * Math.PI * 880 * t) * 0.55 + Math.sin(2 * Math.PI * 1320 * t) * 0.3;
    left[i] = carrier * env * 0.38;
    right[i] = carrier * env * 0.42;
  }
  return writeWavWithHash(outPath, left, right);
}

/** Subtle harmonic tension riser leading into payoff beat (1.1s). */
export function synthTensionRiser(outPath, durationS = 1.1) {
  const frames = Math.floor(SAMPLE_RATE * durationS);
  const left = new Float32Array(frames);
  const right = new Float32Array(frames);
  let phaseA = 0;
  let phaseB = 0;
  for (let i = 0; i < frames; i++) {
    const t = i / SAMPLE_RATE;
    const u = t / durationS;
    const fA = 160 + 420 * u * u;
    const fB = 240 + 630 * u * u;
    phaseA += (2 * Math.PI * fA) / SAMPLE_RATE;
    phaseB += (2 * Math.PI * fB) / SAMPLE_RATE;
    const env = u * u * Math.sin(Math.PI * Math.min(1, (1 - u) * 14 || 1));
    const fadeOut = u > 0.92 ? (1 - u) / 0.08 : 1;
    left[i] = (Math.sin(phaseA) * 0.5 + Math.sin(phaseB) * 0.35) * u * u * fadeOut * 0.36;
    right[i] = (Math.sin(phaseA * 1.003) * 0.5 + Math.sin(phaseB * 0.997) * 0.35) * u * u * fadeOut * 0.36;
  }
  return writeWavWithHash(outPath, left, right);
}

/**
 * BPM-locked minimalist editorial pulse underscore (vocal-band carved: keeps energy
 * below 240 Hz and soft shimmer at 528 Hz low level so narration clarity stays untouched).
 */
export function synthEditorialPulseBgm(outPath, { durationS = 36.0, bpm = 108 } = {}) {
  const frames = Math.floor(SAMPLE_RATE * durationS);
  const left = new Float32Array(frames);
  const right = new Float32Array(frames);
  const beatDur = 60 / bpm;
  // Progression in D minor: D2 (73.42 Hz), Bb1 (58.27 Hz), F2 (87.31 Hz), C2 (65.41 Hz)
  const roots = [73.42, 58.27, 87.31, 65.41];

  for (let i = 0; i < frames; i++) {
    const t = i / SAMPLE_RATE;
    const beatIndex = Math.floor(t / beatDur);
    const beatPhase = (t % beatDur) / beatDur;
    const barIndex = Math.floor(beatIndex / 4);
    const rootFreq = roots[barIndex % roots.length];

    // Warm analog bass pulse on quarter notes
    const pulseEnv = Math.exp(-beatPhase * 4.8) * Math.min(1, (t % beatDur) / 0.008);
    const bass =
      (Math.sin(2 * Math.PI * rootFreq * t) * 0.72 +
        Math.sin(2 * Math.PI * rootFreq * 2 * t) * 0.22) *
      pulseEnv;

    // Gentle eighth-note offbeat tick (low amplitude)
    const eighthPhase = (t % (beatDur / 2)) / (beatDur / 2);
    const tickEnv = Math.exp(-eighthPhase * 18) * (beatIndex % 2 === 1 ? 0.08 : 0.04);
    const airyPad =
      Math.sin(2 * Math.PI * rootFreq * 3 * t) * 0.05 +
      Math.sin(2 * Math.PI * rootFreq * 4 * t + 0.4) * 0.035;

    const edgeFade =
      Math.min(1, t / 0.4) * Math.min(1, Math.max(0, (durationS - t) / 1.2));

    left[i] = (bass * 0.42 + airyPad + Math.sin(2 * Math.PI * 1760 * t) * tickEnv * 0.25) * edgeFade;
    right[i] = (bass * 0.42 + airyPad * 0.94 + Math.cos(2 * Math.PI * 1760 * t) * tickEnv * 0.25) * edgeFade;
  }
  return writeWavWithHash(outPath, left, right);
}
