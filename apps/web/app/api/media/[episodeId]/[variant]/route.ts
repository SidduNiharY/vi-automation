import { NextRequest, NextResponse } from "next/server";
import {
  resolveInternalApiOrigin,
  UpstreamConfigError,
} from "@/lib/bff/proxy";
import {
  readSecretFromEnvOrFile,
  resolveVerifiedRouteOwner,
  type SecurityEnv,
} from "@/lib/security/guard";

const EPISODE_ID_RE = /^[a-z0-9][a-z0-9_-]{2,127}$/;
const ALLOWED_MEDIA_VARIANTS = new Set<string>([
  "short_9x16_proxy",
  "long_16x9_proxy",
  "short_9x16_master",
  "review_beats",
  "review_phone",
  "preview_voice",
  "storyboard_grid",
]);

interface MediaRouteContext {
  params: Promise<{ episodeId: string; variant: string }>;
}

/**
 * Authenticated zero-buffer Range-streaming BFF proxy for rendered MP4s & QA sheets (U20).
 * Verifies Tailscale owner identity, validates episode/variant allowlists, forwards `Range`
 * + `X-Service-Token` + `X-Verified-Owner` to internal `vi-api`, and pipes `upstreamRes.body`
 * directly without buffering in vi-web's 512 MB RAM budget.
 */
export async function handleMediaProxyGet(
  request: NextRequest,
  context: MediaRouteContext,
  options?: {
    env?: SecurityEnv;
    fetchImpl?: typeof fetch;
  },
): Promise<Response> {
  const env = options?.env ?? (process.env as SecurityEnv);
  const fetchImpl = options?.fetchImpl ?? fetch;

  const auth = resolveVerifiedRouteOwner(request, env);
  if (!auth.ok) {
    return NextResponse.json(
      { error: auth.error, detail: auth.detail },
      { status: auth.status, headers: { "Cache-Control": "private, no-store" } },
    );
  }

  const { episodeId, variant } = await context.params;
  if (!EPISODE_ID_RE.test(episodeId)) {
    return NextResponse.json(
      {
        error: "invalid_episode_id",
        detail: "Invalid episodeId format rejected (VSEC-24).",
      },
      { status: 400, headers: { "Cache-Control": "private, no-store" } },
    );
  }

  if (!ALLOWED_MEDIA_VARIANTS.has(variant)) {
    return NextResponse.json(
      {
        error: "invalid_media_variant",
        detail: "Media variant is not in the approved U20 allowlist.",
      },
      { status: 400, headers: { "Cache-Control": "private, no-store" } },
    );
  }

  let origin: string;
  try {
    origin = resolveInternalApiOrigin(env);
  } catch (err) {
    const status = err instanceof UpstreamConfigError ? err.status : 500;
    const detail = err instanceof Error ? err.message : "Invalid VI_API_URL";
    return NextResponse.json(
      { error: "upstream_config_error", detail },
      { status, headers: { "Cache-Control": "private, no-store" } },
    );
  }

  const webServiceToken = readSecretFromEnvOrFile(
    env.VI_WEB_SERVICE_TOKEN ?? env.VI_WEB_TOKEN,
    env.VI_WEB_TOKEN_FILE ?? env.VI_WEB_SERVICE_TOKEN_FILE,
    "/run/secrets/vi_web_token",
  );
  if (!webServiceToken) {
    return NextResponse.json(
      {
        error: "upstream_config_error",
        detail: "Missing internal vi_web_token secret for media streaming (VSEC-10).",
      },
      { status: 503, headers: { "Cache-Control": "private, no-store" } },
    );
  }

  const upstreamHeaders = new Headers({
    "X-Service-Token": webServiceToken,
    "X-Verified-Owner": auth.ownerLogin,
  });
  const rangeHeader = request.headers.get("range");
  if (rangeHeader) {
    upstreamHeaders.set("Range", rangeHeader);
  }

  const targetUrl = `${origin}/v1/media/${encodeURIComponent(episodeId)}/${encodeURIComponent(variant)}`;

  try {
    const upstreamRes = await fetchImpl(targetUrl, {
      method: "GET",
      headers: upstreamHeaders,
      redirect: "error",
      cache: "no-store",
      signal: AbortSignal.timeout(30_000),
    });

    const responseHeaders = new Headers({
      "Cache-Control": "private, no-store",
      "Cross-Origin-Resource-Policy": "same-origin",
      "X-Content-Type-Options": "nosniff",
    });

    for (const headerName of [
      "content-type",
      "content-length",
      "content-range",
      "accept-ranges",
      "etag",
      "last-modified",
    ]) {
      const value = upstreamRes.headers.get(headerName);
      if (value) {
        responseHeaders.set(headerName, value);
      }
    }

    return new Response(upstreamRes.body, {
      status: upstreamRes.status,
      headers: responseHeaders,
    });
  } catch {
    return NextResponse.json(
      {
        error: "upstream_unavailable",
        detail: "Internal vi-api media stream unreachable from vi-web BFF.",
      },
      { status: 502, headers: { "Cache-Control": "private, no-store" } },
    );
  }
}

export async function GET(
  request: NextRequest,
  context: MediaRouteContext,
): Promise<Response> {
  return handleMediaProxyGet(request, context);
}
