import type { NextRequest, NextResponse } from "next/server";
import { handleSecurityMiddleware } from "@/lib/security/middleware";

/**
 * Next.js 16 Security Proxy (`proxy.ts`, successor to `middleware.ts`).
 * Enforces VSEC-24 Host allowlist (400), CSRF Origin/Referer (403),
 * Tailscale-User-Login identity (401/403), /api/mac/* constant-time X-Service-Token,
 * and fresh per-request cryptographic CSP nonces.
 */
export function proxy(request: NextRequest): NextResponse {
  return handleSecurityMiddleware(request);
}

export const config = {
  matcher: [
    "/((?!_next/static|_next/image|favicon.ico).*)",
  ],
};
