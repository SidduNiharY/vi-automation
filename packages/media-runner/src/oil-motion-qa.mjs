/**
 * Deterministic Seamless-Loop Edge Seam & Alpha-Matte Verification (U18).
 *
 * Inspired by `open-design/oil-motion` (`loop_cleanup.py`, `media_edges.py`, `production_gate.py`).
 * Pure Node.js with zero external dependencies and zero network access (`network_mode: none`).
 */

function assertRgbaBuffer(buf, width, height, label) {
  if (!Number.isInteger(width) || width <= 0 || !Number.isInteger(height) || height <= 0) {
    throw new Error(`${label}: width (${width}) and height (${height}) must be positive integers`);
  }
  const expectedBytes = width * height * 4;
  if (!buf || typeof buf.length !== "number" || buf.length !== expectedBytes) {
    throw new Error(
      `${label}: expected RGBA buffer of length ${expectedBytes} (${width}x${height}x4), got ${buf?.length ?? "null"}`,
    );
  }
}

/**
 * Measure pixel continuity between the first and last RGBA frames of a looping clip.
 */
export function analyzeLoopSeam(firstFrameRgba, lastFrameRgba, width, height, options = {}) {
  assertRgbaBuffer(firstFrameRgba, width, height, "firstFrameRgba");
  assertRgbaBuffer(lastFrameRgba, width, height, "lastFrameRgba");

  const maxMeanDelta = Number(options.maxMeanDelta ?? 8.0);
  const maxBorderDelta = Number(options.maxBorderDelta ?? 12.0);

  const pixelCount = width * height;
  let totalAbsDiff = 0;
  let borderAbsDiff = 0;
  let borderPixels = 0;
  let maxChannelDiff = 0;

  for (let y = 0; y < height; y += 1) {
    const isBorderY = y === 0 || y === height - 1;
    for (let x = 0; x < width; x += 1) {
      const idx = (y * width + x) * 4;
      const dr = Math.abs(firstFrameRgba[idx] - lastFrameRgba[idx]);
      const dg = Math.abs(firstFrameRgba[idx + 1] - lastFrameRgba[idx + 1]);
      const db = Math.abs(firstFrameRgba[idx + 2] - lastFrameRgba[idx + 2]);
      const da = Math.abs(firstFrameRgba[idx + 3] - lastFrameRgba[idx + 3]);
      const pxMean = (dr + dg + db + da) / 4;
      totalAbsDiff += pxMean;
      maxChannelDiff = Math.max(maxChannelDiff, dr, dg, db, da);

      if (isBorderY || x === 0 || x === width - 1) {
        borderAbsDiff += pxMean;
        borderPixels += 1;
      }
    }
  }

  const meanDelta = Number((totalAbsDiff / pixelCount).toFixed(4));
  const borderMeanDelta = Number((borderAbsDiff / Math.max(1, borderPixels)).toFixed(4));
  const normalizedSeamEnergy = Number((meanDelta / 255).toFixed(6));
  const isSeamless = meanDelta <= maxMeanDelta && borderMeanDelta <= maxBorderDelta;

  let cleanupAction = "pass";
  let recommendedCrossfadeFrames = 0;
  if (!isSeamless) {
    if (meanDelta <= maxMeanDelta * 3) {
      cleanupAction = "apply_crossfade_blend";
      recommendedCrossfadeFrames = 6;
    } else {
      cleanupAction = "trim_tail_frames";
      recommendedCrossfadeFrames = 12;
    }
  }

  return {
    width,
    height,
    meanDelta,
    borderMeanDelta,
    maxChannelDiff,
    normalizedSeamEnergy,
    isSeamless,
    cleanupAction,
    recommendedCrossfadeFrames,
  };
}

/**
 * Verify alpha-matte cutout edges for halo fringe, jagged spillover, and outer-border bleed.
 */
export function analyzeAlphaMatteEdges(rgbaBuffer, width, height, options = {}) {
  assertRgbaBuffer(rgbaBuffer, width, height, "rgbaBuffer");

  const maxHaloRatio = Number(options.maxHaloRatio ?? 0.18);
  const maxBorderBleedRatio = Number(options.maxBorderBleedRatio ?? 0.15);
  const haloLumaThreshold = Number(options.haloLumaThreshold ?? 220);

  let opaqueCount = 0;
  let semiTransparentCount = 0;
  let haloPixelCount = 0;
  let borderOpaqueCount = 0;
  let borderTotalCount = 0;

  for (let y = 0; y < height; y += 1) {
    const isBorderY = y === 0 || y === height - 1;
    for (let x = 0; x < width; x += 1) {
      const idx = (y * width + x) * 4;
      const r = rgbaBuffer[idx];
      const g = rgbaBuffer[idx + 1];
      const b = rgbaBuffer[idx + 2];
      const a = rgbaBuffer[idx + 3];

      if (a >= 245) {
        opaqueCount += 1;
      } else if (a > 10) {
        semiTransparentCount += 1;
        const luma = 0.2126 * r + 0.7152 * g + 0.0722 * b;
        // Bright white/green matte fringe on low-alpha edge pixels signals halo contamination.
        if (luma >= haloLumaThreshold || (g > r + 45 && g > b + 45)) {
          haloPixelCount += 1;
        }
      }

      if (isBorderY || x === 0 || x === width - 1) {
        borderTotalCount += 1;
        if (a > 20) {
          borderOpaqueCount += 1;
        }
      }
    }
  }

  const haloRatio =
    semiTransparentCount > 0 ? Number((haloPixelCount / semiTransparentCount).toFixed(4)) : 0;
  const semiTransparentEdgeRatio =
    opaqueCount + semiTransparentCount > 0
      ? Number((semiTransparentCount / (opaqueCount + semiTransparentCount)).toFixed(4))
      : 0;
  const borderBleedRatio = Number((borderOpaqueCount / Math.max(1, borderTotalCount)).toFixed(4));

  const defects = [];
  if (haloRatio > maxHaloRatio) {
    defects.push(`alpha_halo_fringe:${haloRatio}`);
  }
  if (borderBleedRatio > maxBorderBleedRatio) {
    defects.push(`outer_border_bleed:${borderBleedRatio}`);
  }

  const edgeClean = defects.length === 0;
  return {
    width,
    height,
    opaqueCount,
    semiTransparentCount,
    haloPixelCount,
    haloRatio,
    semiTransparentEdgeRatio,
    borderOpaqueCount,
    borderBleedRatio,
    edgeClean,
    recommendedFeatherPx: edgeClean ? 0 : 1.5,
    defects,
  };
}

/**
 * Combined `oil-motion`-style deterministic production gate for seamless loops & cutout edges.
 */
export function runOilMotionProductionGate({
  firstFrameRgba,
  lastFrameRgba,
  foregroundRgba = null,
  width,
  height,
  options = {},
}) {
  const loopSeam = analyzeLoopSeam(firstFrameRgba, lastFrameRgba, width, height, options);
  const alphaEdges = foregroundRgba
    ? analyzeAlphaMatteEdges(foregroundRgba, width, height, options)
    : null;

  const recommendations = [];
  if (!loopSeam.isSeamless) {
    recommendations.push(
      `Loop seam delta ${loopSeam.meanDelta}: ${loopSeam.cleanupAction} (${loopSeam.recommendedCrossfadeFrames}f)`,
    );
  }
  if (alphaEdges && !alphaEdges.edgeClean) {
    recommendations.push(
      `Alpha matte defects (${alphaEdges.defects.join(", ")}): apply ${alphaEdges.recommendedFeatherPx}px edge feather/erode`,
    );
  }

  return {
    passed: loopSeam.isSeamless && (alphaEdges ? alphaEdges.edgeClean : true),
    loopSeam,
    alphaEdges,
    recommendations,
  };
}
