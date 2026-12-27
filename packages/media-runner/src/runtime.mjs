/**
 * Node v22.21.1 runtime pinning & VSEC-39 pre-flight commercial license guards
 * for HyperFrames (v0.10.43) and Archify (v3.3.0).
 *
 * Enforces:
 * 1. Node.js >= 22.19.0 (blocks default macOS PATH v20.19.6 before spawning).
 * 2. Node 22 bin directory prepended to PATH so child `npx` processes inside
 *    `plugin-cli.mjs` also execute on Node v22.21.1.
 * 3. Pinned plugin entrypoints (`plugin-cli.mjs` and `archify.mjs`), never bare `npx hyperframes`.
 * 4. VSEC-39 audio/model guard blocking `musicgen-small`, `OmniVoice`, `F5-TTS`,
 *    `edge-tts`, `Pixabay Audio`, `CC BY-SA`, `FLUX.1-dev`, `SDXL Turbo`,
 *    `Depth Anything V2 Base/Large/Giant`, and `Sora 2`.
 */

import { spawnSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, delimiter, join, resolve } from "node:path";

export const PINNED_MAC_NODE22 = "/Users/siddumanju/.nvm/versions/node/v22.21.1/bin/node";

export const DEFAULT_HYPERFRAMES_PLUGIN_CLI =
  process.env.VI_HYPERFRAMES_PLUGIN_CLI ||
  join(homedir(), ".gemini/config/plugins/hyperframes/skills/hyperframes/scripts/plugin-cli.mjs");

export const DEFAULT_ARCHIFY_CLI =
  process.env.VI_ARCHIFY_CLI ||
  join(homedir(), ".gemini/config/plugins/archify/skills/archify/bin/archify.mjs");

export const BANNED_VSEC39_PATTERNS = Object.freeze([
  "musicgen",
  "audiocraft",
  "omnivoice",
  "breeze-tts-2",
  "llama-outetts",
  "drama-3-gguf",
  "sherpa-onnx-pocket-tts",
  "f5-tts",
  "edge-tts",
  "elevenlabs-free",
  "pixabay",
  "flux-1-dev",
  "flux.1-dev",
  "flux-dev",
  "sdxl-turbo",
  "depth-anything-v2-base",
  "depth-anything-v2-large",
  "depth-anything-v2-giant",
  "pulid",
  "insightface",
  "ip-adapter-flux",
  "ip-adapter-faceid",
  "higgsfield-free",
  "higgsfield-lite",
  "sora-2",
  "cc-by-sa",
  "cc-by-nc",
]);

export function parseNodeVersion(versionString) {
  const clean = String(versionString).trim().replace(/^v/, "").split(/[-+]/)[0];
  const [majorStr, minorStr, patchStr] = clean.split(".");
  const major = Number(majorStr);
  const minor = Number(minorStr);
  const patch = Number(patchStr ?? 0);
  if (!Number.isInteger(major) || !Number.isInteger(minor)) {
    throw new Error(`Invalid Node.js version string: ${versionString}`);
  }
  return { major, minor, patch };
}

export function assertNode22Compatible(versionString = process.versions.node) {
  const { major, minor, patch } = parseNodeVersion(versionString);
  if (major < 22 || (major === 22 && minor < 19)) {
    throw new Error(
      `V&I media-runner requires Node.js >= 22.19.0 (found v${major}.${minor}.${patch}). ` +
        `Invoke via ${PINNED_MAC_NODE22} or scripts/run_node.sh.`,
    );
  }
  return { major, minor, patch };
}

export function resolveNode22Binary({ env = process.env, execPath = process.execPath } = {}) {
  if (env.VI_NODE_BIN && existsSync(env.VI_NODE_BIN)) {
    return env.VI_NODE_BIN;
  }
  if (existsSync(PINNED_MAC_NODE22)) {
    return PINNED_MAC_NODE22;
  }
  assertNode22Compatible(process.versions.node);
  return execPath;
}

export function buildNode22Env(nodeBin, baseEnv = process.env) {
  const nodeDir = dirname(nodeBin);
  const existingPath = baseEnv.PATH || "";
  const parts = existingPath.split(delimiter).filter(Boolean);
  const deduped = [nodeDir, ...parts.filter((entry) => entry !== nodeDir)];
  return {
    ...baseEnv,
    PATH: deduped.join(delimiter),
    VI_ALLOW_CLOUD_AI: baseEnv.VI_ALLOW_CLOUD_AI === "true" ? "true" : "false",
    HF_HUB_OFFLINE: baseEnv.HF_HUB_OFFLINE ?? "1",
  };
}

export function assertVsec39SafeArgs(args) {
  const joined = args.join(" ").toLowerCase();
  for (const banned of BANNED_VSEC39_PATTERNS) {
    if (joined.includes(banned)) {
      throw new Error(
        `VSEC-39 Commercial License Block: CLI arguments contain banned identifier "${banned}".`,
      );
    }
  }

  // Inspect any `--request <audio_request.json>` payload passed to HyperFrames media-use
  // to ensure unauthenticated runs NEVER fall back to CC-BY-NC `facebook/musicgen-small`.
  const reqIdx = args.indexOf("--request");
  if (reqIdx !== -1 && args[reqIdx + 1]) {
    const reqPath = resolve(args[reqIdx + 1]);
    if (existsSync(reqPath)) {
      const payload = JSON.parse(readFileSync(reqPath, "utf8"));
      validateAudioRequestVsec39(payload, reqPath);
    }
  }
}

export function validateAudioRequestVsec39(payload, sourceLabel = "audio_request.json") {
  if (!payload || typeof payload !== "object") {
    throw new Error(`Invalid audio request payload in ${sourceLabel}`);
  }
  const serialized = JSON.stringify(payload).toLowerCase();
  for (const banned of BANNED_VSEC39_PATTERNS) {
    if (serialized.includes(banned)) {
      throw new Error(
        `VSEC-39 Commercial License Block: ${sourceLabel} references banned model/source "${banned}".`,
      );
    }
  }

  // Explicitly block HyperFrames unauthenticated fallback to `facebook/musicgen-small`!
  const bgmMode = payload.bgm?.mode;
  if (bgmMode !== "none") {
    const allowCloud = process.env.VI_ALLOW_CLOUD_AI === "true";
    const provider = String(payload.bgm?.provider || "").toLowerCase();
    if (!allowCloud || provider !== "lyria-4") {
      throw new Error(
        `VSEC-39 MusicGen Fallback Block: ${sourceLabel} must set "bgm": { "mode": "none" } in Tier 1 ` +
          `(HyperFrames unauthenticated BGM falls back to CC-BY-NC facebook/musicgen-small). ` +
          `Supply pre-generated MIT ACE-Step 1.5, CC0 FreePD, or procedural WAV BGM instead.`,
      );
    }
  }

  if (payload.provider === "gemini" && process.env.VI_ALLOW_CLOUD_AI !== "true") {
    throw new Error(
      `VSEC-28 CloudAIDisabledError: ${sourceLabel} requested cloud provider "gemini" while VI_ALLOW_CLOUD_AI=false.`,
    );
  }
  return true;
}

export function buildHyperframesInvocation(
  args,
  {
    nodeBin = resolveNode22Binary(),
    pluginCli = DEFAULT_HYPERFRAMES_PLUGIN_CLI,
    env = process.env,
    cwd = process.cwd(),
  } = {},
) {
  assertVsec39SafeArgs(args);
  if (!existsSync(pluginCli)) {
    throw new Error(`Pinned HyperFrames plugin launcher not found at ${pluginCli}`);
  }
  return {
    command: nodeBin,
    args: [pluginCli, ...args],
    env: buildNode22Env(nodeBin, env),
    cwd,
  };
}

export function buildArchifyInvocation(
  args,
  {
    nodeBin = resolveNode22Binary(),
    archifyCli = DEFAULT_ARCHIFY_CLI,
    env = process.env,
    cwd = process.cwd(),
  } = {},
) {
  assertVsec39SafeArgs(args);
  if (!existsSync(archifyCli)) {
    throw new Error(`Pinned Archify CLI not found at ${archifyCli}`);
  }
  return {
    command: nodeBin,
    args: [archifyCli, ...args],
    env: buildNode22Env(nodeBin, env),
    cwd,
  };
}

export function runPinnedCommand(invocationSpec) {
  const result = spawnSync(invocationSpec.command, invocationSpec.args, {
    cwd: invocationSpec.cwd,
    env: invocationSpec.env,
    stdio: "inherit",
  });
  if (result.error) {
    throw result.error;
  }
  return result.status ?? 1;
}
