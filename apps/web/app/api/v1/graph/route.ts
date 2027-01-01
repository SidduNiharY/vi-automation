import { NextRequest, NextResponse } from "next/server";
import { forwardToInternalApi, UpstreamConfigError } from "@/lib/bff/proxy";
import { resolveVerifiedRouteOwner } from "@/lib/security/guard";

/**
 * Authenticated BFF proxy for read-only Second Brain & episode concept graph (`GET /v1/graph`).
 */
export async function GET(request: NextRequest): Promise<Response> {
  const auth = resolveVerifiedRouteOwner(request);
  if (!auth.ok) {
    return NextResponse.json(
      { error: auth.error, detail: auth.detail },
      { status: auth.status, headers: { "Cache-Control": "no-store" } },
    );
  }

  const rawQ = request.nextUrl.searchParams.get("q") ?? "";
  const rawLimit = request.nextUrl.searchParams.get("limit") ?? "60";
  const safeLimit = Math.min(
    120,
    Math.max(1, Number.parseInt(rawLimit, 10) || 60),
  );
  const safeParams = new URLSearchParams();
  if (rawQ.trim()) {
    safeParams.set("q", rawQ.trim().slice(0, 120));
  }
  safeParams.set("limit", String(safeLimit));

  try {
    return await forwardToInternalApi({
      upstreamPath: "/v1/graph",
      queryString: safeParams.toString(),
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
        detail: "Internal vi-api backend unreachable for concept graph.",
      },
      { status: 502, headers: { "Cache-Control": "no-store" } },
    );
  }
}
