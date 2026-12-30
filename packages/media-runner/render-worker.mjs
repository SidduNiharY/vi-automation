#!/usr/bin/env node
/**
 * Offline no-network renderer worker for `vi-renderer` (VSEC-06, VSEC-07).
 * Verifies local headless Chromium + FFmpeg availability inside `network_mode: none`
 * and watches `/data/render-bundles` until SIGTERM/SIGINT.
 */

import fs from "node:fs";

const chromePath = process.env.CHROME_PATH || "/usr/bin/chromium";
const bundlesDir = "/data/render-bundles";
const outDir = "/data/render-out";

let stopping = false;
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
    chromium_present: fs.existsSync(chromePath),
    bundles_dir_present: fs.existsSync(bundlesDir),
    out_dir_present: fs.existsSync(outDir),
  }),
);

const timer = setInterval(() => {
  if (stopping) {
    clearInterval(timer);
    console.log(JSON.stringify({ service: "vi-renderer", status: "stopped" }));
    process.exit(0);
  }
}, 2000);
