import { NextRequest, NextResponse } from "next/server";
import { forwardToInternalApi, UpstreamConfigError } from "@/lib/bff/proxy";
import { getStudioSnapshot } from "@/lib/bff/studio-data";
import { resolveVerifiedRouteOwner } from "@/lib/security/guard";

export async function GET(request: NextRequest): Promise<Response> {
  const auth = resolveVerifiedRouteOwner(request);
  if (!auth.ok) {
    return NextResponse.json(
      { error: auth.error, detail: auth.detail },
      { status: auth.status, headers: { "Cache-Control": "no-store" } },
    );
  }
  const ownerLogin = auth.ownerLogin;

  if (process.env.VI_BFF_STANDALONE_FALLBACK === "true") {
    return NextResponse.json(getStudioSnapshot(), {
      status: 200,
      headers: { "Cache-Control": "no-store" },
    });
  }

  try {
    return await forwardToInternalApi({
      upstreamPath: "/api/v1/overview",
      method: "GET",
      ownerLogin,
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
        detail: "Internal vi-api backend unreachable from vi-web BFF.",
      },
      { status: 502, headers: { "Cache-Control": "no-store" } },
    );
  }
}
