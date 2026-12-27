import { NextRequest, NextResponse } from "next/server";
import {
  CSP_NONCE_HEADER,
  VERIFIED_OWNER_HEADER,
} from "@/lib/security/constants";
import {
  buildStrictCsp,
  enforceSameSiteStrictCookie,
  generateCspNonce,
} from "@/lib/security/crypto";
import {
  evaluateRequestSecurity,
  type SecurityEnv,
} from "@/lib/security/guard";

export function applySecurityResponseHeaders(
  response: NextResponse,
  nonce: string,
  isHttps: boolean,
): NextResponse {
  const csp = buildStrictCsp(nonce);
  response.headers.set("Content-Security-Policy", csp);
  response.headers.set(CSP_NONCE_HEADER, nonce);
  response.headers.set("X-Content-Type-Options", "nosniff");
  response.headers.set("X-Frame-Options", "DENY");
  response.headers.set("Referrer-Policy", "strict-origin-when-cross-origin");
  response.headers.set(
    "Permissions-Policy",
    "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
  );
  response.headers.set("Cross-Origin-Opener-Policy", "same-origin");
  response.headers.set("Cross-Origin-Resource-Policy", "same-origin");
  response.headers.set("Cache-Control", "no-store, max-age=0");

  if (isHttps) {
    response.headers.set(
      "Strict-Transport-Security",
      "max-age=63072000; includeSubDomains",
    );
  }

  const existingCookie = response.headers.get("set-cookie");
  if (existingCookie) {
    response.headers.set(
      "set-cookie",
      enforceSameSiteStrictCookie(existingCookie, isHttps),
    );
  }

  return response;
}

/**
 * Hardened Next.js 16 Proxy / Middleware request handler (VSEC-24).
 */
export function handleSecurityMiddleware(
  request: NextRequest,
  env: SecurityEnv = process.env as SecurityEnv,
): NextResponse {
  const nonce = generateCspNonce();
  const forwardedProto = request.headers
    .get("x-forwarded-proto")
    ?.trim()
    .toLowerCase();
  const isHttps =
    forwardedProto === "https" || request.nextUrl.protocol === "https:";

  const decision = evaluateRequestSecurity(
    {
      method: request.method,
      pathname: request.nextUrl.pathname,
      rawHostHeader: request.headers.get("host"),
      fallbackUrlHost: request.nextUrl.host,
      forwardedHostHeader: request.headers.get("x-forwarded-host"),
      originHeader: request.headers.get("origin"),
      refererHeader: request.headers.get("referer"),
      tailscaleLoginHeader: request.headers.get("tailscale-user-login"),
      serviceTokenHeader: request.headers.get("x-service-token"),
      forwardedForHeader: request.headers.get("x-forwarded-for"),
      realIpHeader: request.headers.get("x-real-ip"),
    },
    env,
  );

  if (!decision.allowed) {
    const errorResponse = NextResponse.json(
      {
        error: decision.errorCode,
        detail: decision.detail,
      },
      { status: decision.status },
    );
    return applySecurityResponseHeaders(errorResponse, nonce, isHttps);
  }

  const forwardedHeaders = new Headers(request.headers);
  forwardedHeaders.set(CSP_NONCE_HEADER, nonce);
  forwardedHeaders.set(VERIFIED_OWNER_HEADER, decision.ownerLogin);
  // Prevent untrusted client headers from spoofing internal BFF tokens downstream
  forwardedHeaders.delete("x-internal-bff-verified");
  forwardedHeaders.set("x-internal-bff-verified", "1");

  const nextResponse = NextResponse.next({
    request: {
      headers: forwardedHeaders,
    },
  });

  return applySecurityResponseHeaders(nextResponse, nonce, isHttps);
}
