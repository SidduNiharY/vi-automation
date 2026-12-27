import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";
import {
  buildStrictCsp,
  constantTimeTokenEquals,
  enforceSameSiteStrictCookie,
  generateCspNonce,
} from "@/lib/security/crypto";
import {
  evaluateRequestSecurity,
  type SecurityEnv,
} from "@/lib/security/guard";
import { handleSecurityMiddleware } from "@/lib/security/middleware";

const BASE_ENV: SecurityEnv = {
  VI_OWNER_LOGIN: "siddu@tailnet.ts.net",
  VI_ALLOWED_HOSTS: "jarvis.tailnet.ts.net:8443",
  VI_DEV_ALLOW_LOCAL_AUTH: "false",
  VI_MAC_API_TOKEN: "mac-secret-token-0123456789abcdef0123456789",
  VI_WEB_SERVICE_TOKEN: "web-secret-token-abcdef0123456789abcdef0123",
};

describe("VSEC-24 Host Allowlist, CSRF, Tailscale Identity & Mac Token Guard", () => {
  it("returns 400 Bad Request on foreign or unapproved Host headers", () => {
    const req = new NextRequest("http://evil.attacker.example/review", {
      method: "GET",
      headers: {
        host: "evil.attacker.example",
        "tailscale-user-login": "siddu@tailnet.ts.net",
      },
    });
    const res = handleSecurityMiddleware(req, BASE_ENV);
    expect(res.status).toBe(400);
  });

  it("returns 400 Bad Request when X-Forwarded-Host mismatches Host", () => {
    const req = new NextRequest("http://127.0.0.1:18300/review", {
      method: "GET",
      headers: {
        host: "127.0.0.1:18300",
        "x-forwarded-host": "evil.attacker.example",
        "tailscale-user-login": "siddu@tailnet.ts.net",
      },
    });
    const res = handleSecurityMiddleware(req, BASE_ENV);
    expect(res.status).toBe(400);
  });

  it("allows configured Tailscale Serve Host (jarvis.tailnet.ts.net:8443) with matching owner login", () => {
    const req = new NextRequest("https://jarvis.tailnet.ts.net:8443/review", {
      method: "GET",
      headers: {
        host: "jarvis.tailnet.ts.net:8443",
        "tailscale-user-login": "siddu@tailnet.ts.net",
      },
    });
    const res = handleSecurityMiddleware(req, BASE_ENV);
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Security-Policy")).toContain(
      "frame-ancestors 'none'",
    );
  });

  it("returns 401 Unauthorized when Tailscale-User-Login is missing and dev loopback bypass is off", () => {
    const req = new NextRequest("http://127.0.0.1:18300/review", {
      method: "GET",
      headers: {
        host: "127.0.0.1:18300",
      },
    });
    const res = handleSecurityMiddleware(req, BASE_ENV);
    expect(res.status).toBe(401);
  });

  it("returns 403 Forbidden when Tailscale-User-Login belongs to a non-owner tailnet member", () => {
    const req = new NextRequest("https://jarvis.tailnet.ts.net:8443/security", {
      method: "GET",
      headers: {
        host: "jarvis.tailnet.ts.net:8443",
        "tailscale-user-login": "intruder@tailnet.ts.net",
      },
    });
    const res = handleSecurityMiddleware(req, BASE_ENV);
    expect(res.status).toBe(403);
  });

  it("permits VI_DEV_ALLOW_LOCAL_AUTH=true strictly on loopback and blocks non-loopback X-Forwarded-For", () => {
    const devEnv: SecurityEnv = {
      ...BASE_ENV,
      VI_DEV_ALLOW_LOCAL_AUTH: "true",
    };

    const loopbackDecision = evaluateRequestSecurity(
      {
        method: "GET",
        pathname: "/",
        rawHostHeader: "127.0.0.1:18300",
        fallbackUrlHost: "127.0.0.1:18300",
        forwardedHostHeader: null,
        originHeader: null,
        refererHeader: null,
        tailscaleLoginHeader: null,
        serviceTokenHeader: null,
        forwardedForHeader: "127.0.0.1",
        realIpHeader: "127.0.0.1",
      },
      devEnv,
    );
    expect(loopbackDecision.allowed).toBe(true);

    const spoofedRemoteDecision = evaluateRequestSecurity(
      {
        method: "GET",
        pathname: "/",
        rawHostHeader: "127.0.0.1:18300",
        fallbackUrlHost: "127.0.0.1:18300",
        forwardedHostHeader: null,
        originHeader: null,
        refererHeader: null,
        tailscaleLoginHeader: null,
        serviceTokenHeader: null,
        forwardedForHeader: "100.88.12.34",
        realIpHeader: null,
      },
      devEnv,
    );
    expect(spoofedRemoteDecision.allowed).toBe(false);
    if (!spoofedRemoteDecision.allowed) {
      expect(spoofedRemoteDecision.status).toBe(401);
    }
  });

  it("returns 403 Forbidden on CSRF Origin mismatch or missing Origin/Referer on mutating routes", () => {
    for (const method of ["POST", "PUT", "PATCH", "DELETE"]) {
      const badOriginReq = new NextRequest(
        "https://jarvis.tailnet.ts.net:8443/api/tickets/mint",
        {
          method,
          headers: {
            host: "jarvis.tailnet.ts.net:8443",
            origin: "https://csrf.evil.example",
            "tailscale-user-login": "siddu@tailnet.ts.net",
          },
        },
      );
      expect(handleSecurityMiddleware(badOriginReq, BASE_ENV).status).toBe(403);

      const missingOriginReq = new NextRequest(
        "https://jarvis.tailnet.ts.net:8443/api/tickets/mint",
        {
          method,
          headers: {
            host: "jarvis.tailnet.ts.net:8443",
            "tailscale-user-login": "siddu@tailnet.ts.net",
          },
        },
      );
      expect(handleSecurityMiddleware(missingOriginReq, BASE_ENV).status).toBe(
        403,
      );
    }
  });

  it("allows mutating requests when same-origin Origin matches allowlisted Host", () => {
    const validPost = new NextRequest(
      "https://jarvis.tailnet.ts.net:8443/api/tickets/mint",
      {
        method: "POST",
        headers: {
          host: "jarvis.tailnet.ts.net:8443",
          origin: "https://jarvis.tailnet.ts.net:8443",
          "tailscale-user-login": "siddu@tailnet.ts.net",
        },
      },
    );
    const res = handleSecurityMiddleware(validPost, BASE_ENV);
    expect(res.status).toBe(200);
  });

  it("enforces dual-factor Tailscale-User-Login + constant-time X-Service-Token on /api/mac/*", () => {
    const missingTokenReq = new NextRequest(
      "https://jarvis.tailnet.ts.net:8443/api/mac/episodes",
      {
        method: "POST",
        headers: {
          host: "jarvis.tailnet.ts.net:8443",
          "tailscale-user-login": "siddu@tailnet.ts.net",
        },
      },
    );
    expect(handleSecurityMiddleware(missingTokenReq, BASE_ENV).status).toBe(
      401,
    );

    const wrongTokenReq = new NextRequest(
      "https://jarvis.tailnet.ts.net:8443/api/mac/episodes",
      {
        method: "POST",
        headers: {
          host: "jarvis.tailnet.ts.net:8443",
          "tailscale-user-login": "siddu@tailnet.ts.net",
          "x-service-token": "wrong-mac-token",
        },
      },
    );
    expect(handleSecurityMiddleware(wrongTokenReq, BASE_ENV).status).toBe(401);

    const validMacReq = new NextRequest(
      "https://jarvis.tailnet.ts.net:8443/api/mac/episodes",
      {
        method: "POST",
        headers: {
          host: "jarvis.tailnet.ts.net:8443",
          "tailscale-user-login": "siddu@tailnet.ts.net",
          "x-service-token": BASE_ENV.VI_MAC_API_TOKEN!,
        },
      },
    );
    expect(handleSecurityMiddleware(validMacReq, BASE_ENV).status).toBe(200);
  });
});

describe("Cryptographic CSP Nonces, Constant-Time Token Check & SameSite=Strict Cookies", () => {
  it("generates unique 144-bit base64 CSP nonces per request with zero unsafe-eval or external CDNs", () => {
    const seen = new Set<string>();
    for (let i = 0; i < 128; i += 1) {
      const nonce = generateCspNonce();
      expect(nonce.length).toBeGreaterThanOrEqual(24);
      expect(seen.has(nonce)).toBe(false);
      seen.add(nonce);
    }

    const sampleNonce = generateCspNonce();
    const csp = buildStrictCsp(sampleNonce);
    expect(csp).toContain(`'nonce-${sampleNonce}'`);
    expect(csp).toContain("frame-ancestors 'none'");
    expect(csp).toContain("default-src 'none'");
    expect(csp).not.toContain("unsafe-eval");
    expect(csp).not.toContain("unsafe-inline");
    expect(csp).not.toContain("https://");
  });

  it("verifies tokens via HMAC-SHA256 timingSafeEqual across mismatched lengths and empty inputs", () => {
    expect(constantTimeTokenEquals("secret-abc-123", "secret-abc-123")).toBe(
      true,
    );
    expect(constantTimeTokenEquals("secret-abc-123", "secret-abc-124")).toBe(
      false,
    );
    expect(constantTimeTokenEquals("short", "much-longer-expected-secret")).toBe(
      false,
    );
    expect(constantTimeTokenEquals("", "")).toBe(false);
    expect(constantTimeTokenEquals(null, "expected")).toBe(false);
    expect(constantTimeTokenEquals("provided", undefined)).toBe(false);
  });

  it("rewrites Set-Cookie headers to enforce SameSite=Strict, HttpOnly, and Secure on HTTPS", () => {
    const hardened = enforceSameSiteStrictCookie(
      "vi_session=abc123; SameSite=Lax; Path=/review",
      true,
    );
    expect(hardened).toContain("SameSite=Strict");
    expect(hardened).toContain("HttpOnly");
    expect(hardened).toContain("Secure");
    expect(hardened).toContain("Path=/");
    expect(hardened).not.toContain("SameSite=Lax");
  });
});
