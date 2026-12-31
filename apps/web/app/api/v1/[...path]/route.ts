import { NextRequest, NextResponse } from "next/server";
import {
  forwardToInternalApi,
  sanitizeUpstreamPathSegments,
  UpstreamConfigError,
} from "@/lib/bff/proxy";
import { resolveVerifiedRouteOwner } from "@/lib/security/guard";

interface RouteContext {
  params: Promise<{ path: string[] }>;
}

async function proxyV1Request(
  request: NextRequest,
  context: RouteContext,
  method: "GET" | "POST",
): Promise<Response> {
  const auth = resolveVerifiedRouteOwner(request);
  if (!auth.ok) {
    return NextResponse.json(
      { error: auth.error, detail: auth.detail },
      { status: auth.status, headers: { "Cache-Control": "no-store" } },
    );
  }
  const ownerLogin = auth.ownerLogin;

  const { path } = await context.params;
  let cleanSubpath: string;
  try {
    cleanSubpath = sanitizeUpstreamPathSegments(path);
  } catch (err) {
    const detail = err instanceof Error ? err.message : "Invalid BFF path";
    return NextResponse.json(
      { error: "invalid_path", detail },
      { status: 400, headers: { "Cache-Control": "no-store" } },
    );
  }

  const bodyText = method === "POST" ? await request.text() : undefined;

  const timeoutMs =
    cleanSubpath === "jobs/preview-hooks" ? 45_000 : 20_000;

  try {
    return await forwardToInternalApi({
      upstreamPath: `/api/v1/${cleanSubpath}`,
      method,
      ownerLogin,
      body: bodyText,
      contentType: request.headers.get("content-type"),
      queryString: request.nextUrl.search,
      timeoutMs,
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

export async function GET(
  request: NextRequest,
  context: RouteContext,
): Promise<Response> {
  return proxyV1Request(request, context, "GET");
}

export async function POST(
  request: NextRequest,
  context: RouteContext,
): Promise<Response> {
  return proxyV1Request(request, context, "POST");
}
