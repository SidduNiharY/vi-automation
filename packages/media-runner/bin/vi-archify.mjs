#!/Users/siddumanju/.nvm/versions/node/v22.21.1/bin/node
/**
 * Pinned Node v22.21.1 CLI wrapper for Archify v3.3.0 (`archify.mjs`).
 */

import {
  assertNode22Compatible,
  buildArchifyInvocation,
  runPinnedCommand,
} from "../src/runtime.mjs";

try {
  assertNode22Compatible(process.versions.node);
  const spec = buildArchifyInvocation(process.argv.slice(2));
  process.exitCode = runPinnedCommand(spec);
} catch (error) {
  console.error(`[vi-archify] ${error.message}`);
  process.exitCode = 1;
}
