#!/Users/siddumanju/.nvm/versions/node/v22.21.1/bin/node
/**
 * Pinned Node v22.21.1 CLI wrapper for HyperFrames v0.10.43 (`plugin-cli.mjs`).
 * Never uses bare `npx hyperframes` or default macOS PATH `node v20.19.6`.
 */

import {
  assertNode22Compatible,
  buildHyperframesInvocation,
  runPinnedCommand,
} from "../src/runtime.mjs";

try {
  assertNode22Compatible(process.versions.node);
  const spec = buildHyperframesInvocation(process.argv.slice(2));
  process.exitCode = runPinnedCommand(spec);
} catch (error) {
  console.error(`[vi-hyperframes] ${error.message}`);
  process.exitCode = 1;
}
