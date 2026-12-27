import { NextRequest, NextResponse } from "next/server";
import {
  forwardToInternalApi,
  sanitizeUpstreamPathSegments,
  UpstreamConfigError,
} from "@/lib/bff/proxy";
import { constantTimeTokenEquals } from "@/lib/security/crypto";
import {
  isStrictLoopbackRequest,
  readSecretFromEnvOrFile,
  type SecurityEnv,
} from "@/lib/security/guard";

interface MacRouteContext {
  params: Promise<{ path: string[] }>;
}

const MAX_MAC_PAYLOAD_BYTES = 50 * 1024 * 1024; // 50 MB hard cap matching VSEC-21 / VSEC-36

/**
 * Defense-in-depth dual-factor check inside `/api/mac/*` route handler:
 * 1. Constant-time `X-Service-Token` verification against `vi_mac_api_token`.
 * 2. `Tailscale-User-Login` verification against `VI_OWNER_LOGIN` (or strict loopback dev bypass).
 * Note: Uploaded assets/specs NEVER bypass human publish confirmation tickets (VSEC-35)
 * and are handed off to `vi-api` -> `vi-intake-parser` (`VSEC-36`).
 */
function verifyMacDualFactor(
  request: NextRequest,
  env: SecurityEnv = process.env as SecurityEnv,
):
  | { ok: true; ownerLogin: string }
  | { ok: false; status: 401 | 403; error: string; detail: string } {
  const expectedMacToken = readSecretFromEnvOrFile(
    env.VI_MAC_API_TOKEN,
    env.VI_MAC_API_TOKEN_FILE,
    "/run/secrets/vi_mac_api_token",
  );
  const providedMacToken = request.headers.get("x-service-token");

  if (!constantTimeTokenEquals(providedMacToken, expectedMacToken)) {
    return {
      ok: false,
      status: 401,
      error: "invalid_mac_service_token",
      detail: "Missing or invalid X-Service-Token for /api/mac/* bridge.",
    };
  }

  const configuredOwner = (env.VI_OWNER_LOGIN ?? "").trim().toLowerCase();
  const providedOwner = (request.headers.get("tailscale-user-login") ?? "")
    .trim()
    .toLowerCase();

  if (providedOwner.length > 0) {
    if (!configuredOwner || providedOwner !== configuredOwner) {
      return {
        ok: false,
        status: 403,
        error: "forbidden_tailscale_identity",
        detail: "Tailscale-User-Login does not match VI_OWNER_LOGIN.",
      };
    }
    return { ok: true, ownerLogin: providedOwner };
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
    detail: "Missing Tailscale-User-Login header on /api/mac/* request.",
  };
}

async function handleMacBridge(
  request: NextRequest,
  context: MacRouteContext,
  method: "GET" | "POST",
): Promise<Response> {
  const auth = verifyMacDualFactor(request);
  if (!auth.ok) {
    return NextResponse.json(
      { error: auth.error, detail: auth.detail },
      { status: auth.status, headers: { "Cache-Control": "no-store" } },
    );
  }

  const { path } = await context.params;
  let cleanSubpath: string;
  try {
    cleanSubpath = sanitizeUpstreamPathSegments(path);
  } catch (err) {
    const detail = err instanceof Error ? err.message : "Invalid Mac API path";
    return NextResponse.json(
      { error: "invalid_path", detail },
      { status: 400, headers: { "Cache-Control": "no-store" } },
    );
  }

  // Hard-reject any attempt to trigger direct publish bypass over /api/mac/*
  if (cleanSubpath.startsWith("publish")) {
    return NextResponse.json(
      {
        error: "publish_bypass_forbidden",
        detail:
          "Mac bridge cannot bypass owner single-use confirmation tickets (VSEC-35).",
      },
      { status: 403, headers: { "Cache-Control": "no-store" } },
    );
  }

  let bodyBytes: Uint8Array | undefined;
  if (method === "POST") {
    const contentLength = Number(request.headers.get("content-length") ?? "0");
    if (Number.isFinite(contentLength) && contentLength > MAX_MAC_PAYLOAD_BYTES) {
      return NextResponse.json(
        {
          error: "payload_too_large",
          detail: "Mac upload exceeds 50 MB Intake Gateway cap (VSEC-36).",
        },
        { status: 413, headers: { "Cache-Control": "no-store" } },
      );
    }
    const buffer = await request.arrayBuffer();
    if (buffer.byteLength > MAX_MAC_PAYLOAD_BYTES) {
      return NextResponse.json(
        {
          error: "payload_too_large",
          detail: "Mac upload exceeds 50 MB Intake Gateway cap (VSEC-36).",
        },
        { status: 413, headers: { "Cache-Control": "no-store" } },
      );
    }
    bodyBytes = new Uint8Array(buffer);
  }

  try {
    return await forwardToInternalApi({
      upstreamPath: `/api/mac/${cleanSubpath}`,
      method,
      ownerLogin: auth.ownerLogin,
      body: bodyBytes,
      contentType: request.headers.get("content-type"),
      queryString: request.nextUrl.search,
    });
  } catch (err) {
    if (err instanceof UpstreamConfigError) {
      return NextResponse.json(
        { error: "upstream_config_error", detail: err.message },
        { status: err.status, headers: { "Cache-Control": "no-store" } },
      );
    }
    return NextResponse.json(
      {
        error: "upstream_unavailable",
        detail: "Internal vi-api backend unreachable from Mac bridge.",
      },
      { status: 502, headers: { "Cache-Control": "no-store" } },
    );
  }
}

export async function GET(
  request: NextRequest,
  context: MacRouteContext,
): Promise<Response> {
  return handleMacBridge(request, context, "GET");
}

export async function POST(
  request: NextRequest,
  context: MacRouteContext,
): Promise<Response> {
  return handleMacBridge(request, context, "POST");
}
