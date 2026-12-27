import fs from "node:fs";
import type { NextRequest } from "next/server";
import {
  DEFAULT_ALLOWED_HOSTS,
  LOOPBACK_HOSTNAMES,
  LOOPBACK_IPS,
  MUTATING_METHODS,
  VERIFIED_OWNER_HEADER,
} from "@/lib/security/constants";
import { constantTimeTokenEquals } from "@/lib/security/crypto";

export interface SecurityEnv {
  VI_OWNER_LOGIN?: string;
  VI_PUBLIC_ORIGIN?: string;
  VI_ALLOWED_HOSTS?: string;
  VI_DEV_ALLOW_LOCAL_AUTH?: string;
  VI_MAC_API_TOKEN?: string;
  VI_MAC_API_TOKEN_FILE?: string;
  VI_WEB_TOKEN?: string;
  VI_WEB_TOKEN_FILE?: string;
  VI_WEB_SERVICE_TOKEN?: string;
  VI_WEB_SERVICE_TOKEN_FILE?: string;
  VI_API_URL?: string;
  VI_ALLOW_CLOUD_AI?: string;
  VI_BFF_STANDALONE_FALLBACK?: string;
}

export interface RequestSecurityInput {
  method: string;
  pathname: string;
  rawHostHeader: string | null;
  fallbackUrlHost: string;
  forwardedHostHeader: string | null;
  originHeader: string | null;
  refererHeader: string | null;
  tailscaleLoginHeader: string | null;
  serviceTokenHeader: string | null;
  forwardedForHeader: string | null;
  realIpHeader: string | null;
}

export type SecurityDecision =
  | {
      allowed: true;
      effectiveHost: string;
      ownerLogin: string;
      authMode: "tailscale" | "dev_loopback" | "mac_dual_factor";
    }
  | {
      allowed: false;
      status: 400 | 401 | 403;
      errorCode:
        | "invalid_host"
        | "csrf_origin_mismatch"
        | "missing_tailscale_identity"
        | "forbidden_tailscale_identity"
        | "invalid_mac_service_token";
      detail: string;
    };

/**
 * Safely read a secret from an inline env var or a Docker secret file (`0600`, no symlinks, VSEC-10).
 */
export function readSecretFromEnvOrFile(
  inlineValue: string | undefined,
  configuredFilePath: string | undefined,
  defaultSecretPath: string,
): string | null {
  if (typeof inlineValue === "string" && inlineValue.trim().length > 0) {
    return inlineValue.trim();
  }

  const candidatePath = configuredFilePath?.trim() || defaultSecretPath;
  try {
    if (!fs.existsSync(candidatePath)) {
      return null;
    }
    const stat = fs.lstatSync(candidatePath);
    if (stat.isSymbolicLink() || !stat.isFile()) {
      return null;
    }
    // Enforce VSEC-10: reject secrets readable/writable by group or world
    if ((stat.mode & 0o077) !== 0) {
      return null;
    }
    const content = fs.readFileSync(candidatePath, "utf8").trim();
    return content.length > 0 ? content : null;
  } catch {
    return null;
  }
}

export function parseAllowedHosts(env: SecurityEnv): Set<string> {
  const allowed = new Set<string>(
    DEFAULT_ALLOWED_HOSTS.map((h) => h.toLowerCase()),
  );
  if (env.VI_ALLOWED_HOSTS) {
    for (const entry of env.VI_ALLOWED_HOSTS.split(",")) {
      const normalized = entry.trim().toLowerCase();
      if (normalized.length > 0) {
        allowed.add(normalized);
      }
    }
  }
  if (env.VI_PUBLIC_ORIGIN) {
    try {
      const parsed = new URL(env.VI_PUBLIC_ORIGIN.trim());
      if (
        (parsed.protocol === "http:" || parsed.protocol === "https:") &&
        parsed.host
      ) {
        allowed.add(parsed.host.toLowerCase());
      }
    } catch {
      // Ignore malformed VI_PUBLIC_ORIGIN; strict Host allowlist remains fail-closed.
    }
  }
  return allowed;
}

/**
 * Defense-in-depth owner verification inside Next.js route handlers (VSEC-24).
 * Never falls back to an unauthenticated placeholder identity.
 */
export function resolveVerifiedRouteOwner(
  request: NextRequest,
  env: SecurityEnv = process.env as SecurityEnv,
):
  | { ok: true; ownerLogin: string }
  | { ok: false; status: 401 | 403; error: string; detail: string } {
  const middlewareVerified =
    request.headers.get("x-internal-bff-verified") === "1"
      ? (request.headers.get(VERIFIED_OWNER_HEADER) ?? "").trim().toLowerCase()
      : "";
  if (middlewareVerified.length > 0) {
    return { ok: true, ownerLogin: middlewareVerified };
  }

  const configuredOwner = (env.VI_OWNER_LOGIN ?? "").trim().toLowerCase();
  const tailscaleLogin = (request.headers.get("tailscale-user-login") ?? "")
    .trim()
    .toLowerCase();

  if (tailscaleLogin.length > 0) {
    if (!configuredOwner || tailscaleLogin !== configuredOwner) {
      return {
        ok: false,
        status: 403,
        error: "forbidden_tailscale_identity",
        detail: "Tailscale-User-Login does not match configured VI_OWNER_LOGIN.",
      };
    }
    return { ok: true, ownerLogin: tailscaleLogin };
  }

  const host = (
    request.headers.get("host") ?? request.nextUrl.host
  ).toLowerCase();
  if (
    env.VI_DEV_ALLOW_LOCAL_AUTH === "true" &&
    isStrictLoopbackRequest(
      host,
      request.headers.get("x-forwarded-for"),
      request.headers.get("x-real-ip"),
    )
  ) {
    return {
      ok: true,
      ownerLogin: configuredOwner || "local-dev-owner@loopback",
    };
  }

  return {
    ok: false,
    status: 401,
    error: "missing_tailscale_identity",
    detail:
      "Missing verified Tailscale-User-Login identity in BFF route handler (VSEC-24).",
  };
}

function extractHostname(hostWithPort: string): string {
  const trimmed = hostWithPort.trim().toLowerCase();
  if (trimmed.startsWith("[")) {
    const closeBracket = trimmed.indexOf("]");
    return closeBracket !== -1 ? trimmed.slice(0, closeBracket + 1) : trimmed;
  }
  const colonIdx = trimmed.indexOf(":");
  return colonIdx !== -1 ? trimmed.slice(0, colonIdx) : trimmed;
}

export function isStrictLoopbackRequest(
  effectiveHost: string,
  forwardedForHeader: string | null,
  realIpHeader: string | null,
): boolean {
  const hostname = extractHostname(effectiveHost);
  if (!LOOPBACK_HOSTNAMES.has(hostname)) {
    return false;
  }

  if (forwardedForHeader !== null) {
    const hops = forwardedForHeader
      .split(",")
      .map((ip) => ip.trim().toLowerCase())
      .filter((ip) => ip.length > 0);
    if (hops.length === 0 || hops.some((ip) => !LOOPBACK_IPS.has(ip))) {
      return false;
    }
  }

  if (realIpHeader !== null) {
    const normalizedIp = realIpHeader.trim().toLowerCase();
    if (!LOOPBACK_IPS.has(normalizedIp)) {
      return false;
    }
  }

  return true;
}

function extractOriginHost(headerValue: string): string | null {
  const trimmed = headerValue.trim();
  if (!trimmed || trimmed.toLowerCase() === "null") {
    return null;
  }
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
      return null;
    }
    return parsed.host.toLowerCase();
  } catch {
    return null;
  }
}

export function isMacBridgePath(pathname: string): boolean {
  return pathname === "/api/mac" || pathname.startsWith("/api/mac/");
}

/**
 * Evaluate VSEC-24 perimeter security controls for every incoming request:
 * 1. Strict `Host` (& `X-Forwarded-Host`) allowlist -> 400 Bad Request
 * 2. CSRF `Origin` / `Referer` validation on mutating methods -> 403 Forbidden
 * 3. `Tailscale-User-Login` check against `VI_OWNER_LOGIN` (or strict loopback dev bypass) -> 401/403
 * 4. `/api/mac/*` dual-factor constant-time `X-Service-Token` check -> 401
 */
export function evaluateRequestSecurity(
  input: RequestSecurityInput,
  env: SecurityEnv = process.env as SecurityEnv,
): SecurityDecision {
  const allowedHosts = parseAllowedHosts(env);

  // 1. Strict Host Allowlist (400 Bad Request)
  if (input.rawHostHeader !== null && input.rawHostHeader.trim().length === 0) {
    return {
      allowed: false,
      status: 400,
      errorCode: "invalid_host",
      detail: "Empty Host header rejected (VSEC-24).",
    };
  }

  const candidateHost = (
    input.rawHostHeader !== null ? input.rawHostHeader : input.fallbackUrlHost
  )
    .trim()
    .toLowerCase();

  if (!candidateHost || !allowedHosts.has(candidateHost)) {
    return {
      allowed: false,
      status: 400,
      errorCode: "invalid_host",
      detail: "Foreign Host header rejected by VSEC-24 allowlist.",
    };
  }

  if (input.forwardedHostHeader !== null) {
    const forwardedValues = input.forwardedHostHeader
      .split(",")
      .map((v) => v.trim().toLowerCase())
      .filter((v) => v.length > 0);
    if (
      forwardedValues.length === 0 ||
      forwardedValues.some(
        (fh) => !allowedHosts.has(fh) || fh !== candidateHost,
      )
    ) {
      return {
        allowed: false,
        status: 400,
        errorCode: "invalid_host",
        detail: "Mismatched or unapproved X-Forwarded-Host rejected (VSEC-24).",
      };
    }
  }

  // 2. CSRF Origin / Referer Check on Mutating Methods (403 Forbidden)
  const upperMethod = input.method.toUpperCase();
  const isMacRoute = isMacBridgePath(input.pathname);

  if (MUTATING_METHODS.has(upperMethod)) {
    const hasOrigin = input.originHeader !== null;
    const hasReferer = input.refererHeader !== null;

    if (hasOrigin) {
      const originHost = extractOriginHost(input.originHeader ?? "");
      if (
        !originHost ||
        originHost !== candidateHost ||
        !allowedHosts.has(originHost)
      ) {
        return {
          allowed: false,
          status: 403,
          errorCode: "csrf_origin_mismatch",
          detail: "CSRF Origin mismatch on mutating request (VSEC-24).",
        };
      }
    } else if (hasReferer) {
      const refererHost = extractOriginHost(input.refererHeader ?? "");
      if (
        !refererHost ||
        refererHost !== candidateHost ||
        !allowedHosts.has(refererHost)
      ) {
        return {
          allowed: false,
          status: 403,
          errorCode: "csrf_origin_mismatch",
          detail: "CSRF Referer mismatch on mutating request (VSEC-24).",
        };
      }
    } else if (!isMacRoute) {
      // Browser/UI mutating routes require explicit same-origin Origin or Referer.
      // Programmatic /api/mac/* CLI calls without Origin/Referer are gated by mandatory
      // constant-time X-Service-Token + Tailscale identity below.
      return {
        allowed: false,
        status: 403,
        errorCode: "csrf_origin_mismatch",
        detail:
          "Missing Origin and Referer on mutating browser/BFF route (VSEC-24).",
      };
    }
  }

  // 3. Tailscale-User-Login Identity Verification (401 / 403)
  const configuredOwner = (env.VI_OWNER_LOGIN ?? "").trim().toLowerCase();
  const providedLogin = (input.tailscaleLoginHeader ?? "").trim().toLowerCase();
  const devLoopbackEnabled = env.VI_DEV_ALLOW_LOCAL_AUTH === "true";
  const strictLoopback = isStrictLoopbackRequest(
    candidateHost,
    input.forwardedForHeader,
    input.realIpHeader,
  );

  let resolvedOwner = "";
  let authMode: "tailscale" | "dev_loopback" | "mac_dual_factor" = "tailscale";

  if (providedLogin.length > 0) {
    if (!configuredOwner || providedLogin !== configuredOwner) {
      return {
        allowed: false,
        status: 403,
        errorCode: "forbidden_tailscale_identity",
        detail:
          "Tailscale-User-Login does not match configured VI_OWNER_LOGIN (VSEC-24).",
      };
    }
    resolvedOwner = providedLogin;
  } else if (devLoopbackEnabled && strictLoopback) {
    resolvedOwner = configuredOwner || "local-dev-owner@loopback";
    authMode = "dev_loopback";
  } else {
    return {
      allowed: false,
      status: 401,
      errorCode: "missing_tailscale_identity",
      detail:
        "Missing Tailscale-User-Login header; private Tailscale Serve authentication required (VSEC-24).",
    };
  }

  // 4. /api/mac/* Dual-Factor Constant-Time X-Service-Token Check (401)
  if (isMacRoute) {
    const expectedMacToken = readSecretFromEnvOrFile(
      env.VI_MAC_API_TOKEN,
      env.VI_MAC_API_TOKEN_FILE,
      "/run/secrets/vi_mac_api_token",
    );
    if (!constantTimeTokenEquals(input.serviceTokenHeader, expectedMacToken)) {
      return {
        allowed: false,
        status: 401,
        errorCode: "invalid_mac_service_token",
        detail:
          "Missing or invalid X-Service-Token for MacBook Air M4 API bridge (VSEC-24).",
      };
    }
    authMode = "mac_dual_factor";
  }

  return {
    allowed: true,
    effectiveHost: candidateHost,
    ownerLogin: resolvedOwner,
    authMode,
  };
}
