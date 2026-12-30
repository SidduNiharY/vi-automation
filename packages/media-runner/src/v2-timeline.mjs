/**
 * U12 / U17 Studio V2 60fps Zero-Freeze Timeline Generator
 *
 * Emits deterministic GSAP 3 timelines for:
 * 1. Spring-eased (`back.out(1.7)`, `0.10-0.14s`) word-synced kinetic captions inside
 *    vertical 9:16 safe zones (`y <= 1248`, `x in [120, 888]`).
 * 2. Continuous micro-motion camera rigs covering 100% of every beat duration
 *    (`continuous_motion_coverage === 1.0`, zero frozen frames) at locked 60fps CFR.
 */

export const STUDIO_V2_FPS = 60;
export const SPRING_EASE = "back.out(1.7)";
export const SAFE_ZONE_9X16 = Object.freeze({
  xMin: 120,
  xMax: 888,
  yMin: 288,
  yMax: 1248,
});

/**
 * Quantize a timestamp in seconds to the exact nearest 60fps CFR frame boundary.
 */
export function quantizeToCfrFrame(seconds, fps = STUDIO_V2_FPS) {
  const safeFps = Number(fps);
  if (!Number.isFinite(safeFps) || safeFps < 24 || safeFps > 60) {
    throw new Error(`Invalid CFR fps: ${fps}`);
  }
  const frame = Math.max(0, Math.round(Number(seconds) * safeFps));
  return Number((frame / safeFps).toFixed(4));
}

/**
 * Build spring-eased (`back.out(1.7)`) word-synced caption tween specs from aligned words.
 */
export function buildSpringCaptionCues(
  words,
  {
    fps = STUDIO_V2_FPS,
    popDurationS = 0.12,
    emphasisColor = "#6ee7b7",
    activeColor = "#67e8f9",
    baseColor = "#f8fafc",
    captionY = 1140,
  } = {},
) {
  if (captionY > SAFE_ZONE_9X16.yMax || captionY < SAFE_ZONE_9X16.yMin) {
    throw new Error(
      `Caption y=${captionY} violates 9:16 safe zone [${SAFE_ZONE_9X16.yMin}, ${SAFE_ZONE_9X16.yMax}]`,
    );
  }
  const clampedPop = Math.min(0.14, Math.max(0.1, Number(popDurationS)));

  return words.map((item, idx) => {
    const startS = quantizeToCfrFrame(item.start_s ?? item.start ?? 0, fps);
    const rawEnd = item.end_s ?? item.end ?? startS + 0.2;
    const endS = Math.max(startS + 0.05, quantizeToCfrFrame(rawEnd, fps));
    const isEmphasis = Boolean(item.emphasis);
    const wordId = item.id || `w${idx}`;

    return {
      id: wordId,
      selector: `#${wordId}`,
      text: String(item.word ?? item.text ?? ""),
      startS,
      endS,
      durationS: Number(clampedPop.toFixed(4)),
      ease: SPRING_EASE,
      from: { color: baseColor, scale: 0.92, y: 8 },
      to: {
        color: isEmphasis ? emphasisColor : activeColor,
        scale: isEmphasis ? 1.12 : 1.05,
        y: 0,
      },
      captionY,
      fps,
    };
  });
}

/**
 * Build continuous 100%-coverage micro-motion GSAP rig for a beat (zero frozen frames).
 */
export function buildContinuousMicroMotionRig(
  beatId,
  {
    durationS,
    fps = STUDIO_V2_FPS,
    cameraMotion = "slow_push_in",
    bgSelector = `#${beatId}-bg`,
    uiSelector = `#${beatId}-ui`,
    fgSelector = `#${beatId}-fg`,
    progressSelector = `#${beatId}-progress`,
  } = {},
) {
  const dur = Number(durationS);
  if (!Number.isFinite(dur) || dur <= 0) {
    throw new Error(`Invalid beat durationS for ${beatId}: ${durationS}`);
  }
  const totalFrames = Math.max(1, Math.round(dur * fps));
  const quantizedDur = Number((totalFrames / fps).toFixed(4));

  const presets = {
    slow_push_in: {
      bgFrom: { scale: 1.0, x: 0, y: 0 },
      bgTo: { scale: 1.075, x: -10, y: -12 },
      fgFrom: { scale: 1.0, x: 0, y: 10 },
      fgTo: { scale: 1.04, x: 14, y: -8 },
    },
    lateral_drift: {
      bgFrom: { scale: 1.05, x: -16, y: 0 },
      bgTo: { scale: 1.08, x: 16, y: -6 },
      fgFrom: { scale: 1.02, x: 12, y: 4 },
      fgTo: { scale: 1.04, x: -14, y: -4 },
    },
    dramatic_pull_back: {
      bgFrom: { scale: 1.11, x: 6, y: -8 },
      bgTo: { scale: 1.02, x: -6, y: 6 },
      fgFrom: { scale: 1.05, x: -8, y: -6 },
      fgTo: { scale: 1.0, x: 8, y: 8 },
    },
  };
  const motion = presets[cameraMotion] || presets.slow_push_in;

  return {
    beatId,
    fps,
    durationS: quantizedDur,
    totalFrames,
    continuousMotionCoverage: 1.0,
    cameraMotion,
    tweens: [
      {
        target: bgSelector,
        at: 0,
        duration: quantizedDur,
        ease: "none",
        from: motion.bgFrom,
        to: motion.bgTo,
      },
      {
        target: fgSelector,
        at: 0,
        duration: quantizedDur,
        ease: "sine.inOut",
        from: motion.fgFrom,
        to: motion.fgTo,
      },
      {
        target: uiSelector,
        at: 0,
        duration: Number(Math.min(0.32, quantizedDur * 0.25).toFixed(4)),
        ease: SPRING_EASE,
        from: { opacity: 0.92, y: 16, scale: 0.96 },
        to: { opacity: 1.0, y: 0, scale: 1.0 },
      },
      {
        target: progressSelector,
        at: 0,
        duration: quantizedDur,
        ease: "none",
        from: { scaleX: 0 },
        to: { scaleX: 1 },
      },
    ],
  };
}

/**
 * Emit self-contained GSAP script lines registering a paused 60fps composition timeline.
 */
export function renderGsapV2TimelineScript(compositionId, rig, captionCues = []) {
  const lines = [
    "(function () {",
    "  var tl = gsap.timeline({ paused: true });",
  ];

  for (const tw of rig.tweens) {
    lines.push(
      `  tl.fromTo(${JSON.stringify(tw.target)}, ${JSON.stringify(tw.from)}, ` +
        `${JSON.stringify({ ...tw.to, duration: tw.duration, ease: tw.ease })}, ${tw.at});`,
    );
  }

  for (const cue of captionCues) {
    lines.push(
      `  tl.fromTo(${JSON.stringify(cue.selector)}, ${JSON.stringify(cue.from)}, ` +
        `${JSON.stringify({ ...cue.to, duration: cue.durationS, ease: cue.ease })}, ${cue.startS});`,
    );
  }

  lines.push(`  window.__timelines[${JSON.stringify(compositionId)}] = tl;`);
  lines.push("})();");
  return lines.join("\n");
}
