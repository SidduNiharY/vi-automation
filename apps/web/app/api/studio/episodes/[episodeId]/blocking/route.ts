import { NextRequest, NextResponse } from "next/server";
import { forwardToInternalApi, UpstreamConfigError } from "@/lib/bff/proxy";
import { resolveVerifiedRouteOwner } from "@/lib/security/guard";

const EPISODE_ID_RE = /^[a-z0-9][a-z0-9_-]{2,127}$/;

interface EpisodeBlockingContext {
  params: Promise<{ episodeId: string }>;
}

/**
 * Authenticated BFF proxy for read-only Phase 14 3D stage blocking JSON
 * (`GET /v1/episodes/{id}/blocking`). Enforces Tailscale owner verification and
 * strict episodeId allowlist before forwarding to internal `vi-api`.
 */
export async function GET(
  request: NextRequest,
  context: EpisodeBlockingContext,
): Promise<Response> {
  const auth = resolveVerifiedRouteOwner(request);
  if (!auth.ok) {
    return NextResponse.json(
      { error: auth.error, detail: auth.detail },
      { status: auth.status, headers: { "Cache-Control": "no-store" } },
    );
  }

  const { episodeId } = await context.params;
  if (!EPISODE_ID_RE.test(episodeId)) {
    return NextResponse.json(
      {
        error: "invalid_episode_id",
        detail: "Invalid episodeId format rejected (VSEC-24).",
      },
      { status: 400, headers: { "Cache-Control": "no-store" } },
    );
  }

  try {
    return await forwardToInternalApi({
      upstreamPath: `/v1/episodes/${encodeURIComponent(episodeId)}/blocking`,
      method: "GET",
      ownerLogin: auth.ownerLogin,
      timeoutMs: 15_000,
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
        detail: "Internal vi-api backend unreachable for episode stage blocking.",
      },
      { status: 502, headers: { "Cache-Control": "no-store" } },
    );
  }
}
