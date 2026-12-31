import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const OWNER_HEADERS = {
  "tailscale-user-login": "owner@tailnet.example",
};

test.describe("vi-web Hardened Next.js 16 BFF Security & Accessibility E2E (VSEC-24 / VSEC-35)", () => {
  test("rejects foreign Host headers with 400 Bad Request", async ({
    request,
    baseURL,
  }) => {
    const isTailscaleHttps = Boolean(baseURL?.startsWith("https://"));
    test.skip(
      isTailscaleHttps,
      "Loopback-only check: live Tailscale Serve rejects foreign Host at TLS SNI before reaching vi-web.",
    );
    const res = await request.get("/", {
      headers: {
        ...OWNER_HEADERS,
        Host: "evil.attacker.invalid",
      },
    });
    expect(res.status()).toBe(400);
  });

  test("rejects unauthenticated requests missing Tailscale-User-Login with 401", async ({
    request,
    baseURL,
  }) => {
    const isTailscaleHttps = Boolean(baseURL?.startsWith("https://"));
    test.skip(
      isTailscaleHttps,
      "Loopback-only check: live Tailscale Serve injects authenticated Tailscale-User-Login automatically.",
    );
    const res = await request.get("/review");
    expect(res.status()).toBe(401);
  });

  test("rejects cross-origin mutating requests with 403 Forbidden (CSRF)", async ({
    request,
  }) => {
    const res = await request.post("/api/tickets/mint", {
      headers: {
        ...OWNER_HEADERS,
        Origin: "https://csrf.attacker.invalid",
        "Content-Type": "application/json",
      },
      data: {
        episodeId: "ep-2026-1226-zero-trust-sandboxes",
        artifactSha256:
          "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
        action: "approve_draft",
      },
    });
    expect(res.status()).toBe(403);
  });

  test("rotates fresh cryptographic CSP nonces per request with frame-ancestors 'none'", async ({
    request,
  }) => {
    const res1 = await request.get("/", { headers: OWNER_HEADERS });
    const res2 = await request.get("/", { headers: OWNER_HEADERS });
    expect(res1.status()).toBe(200);
    expect(res2.status()).toBe(200);

    const nonce1 = res1.headers()["x-nonce"];
    const nonce2 = res2.headers()["x-nonce"];
    expect(nonce1).toBeTruthy();
    expect(nonce2).toBeTruthy();
    expect(nonce1).not.toBe(nonce2);

    const csp = res1.headers()["content-security-policy"] ?? "";
    expect(csp).toContain(`'nonce-${nonce1}'`);
    expect(csp).toContain("frame-ancestors 'none'");
    expect(csp).not.toContain("unsafe-eval");
  });

  test("passes WCAG accessibility scan (0 critical Axe violations) across all studio screens", async ({
    browser,
  }) => {
    const context = await browser.newContext({
      extraHTTPHeaders: OWNER_HEADERS,
      ignoreHTTPSErrors: true,
    });
    const page = await context.newPage();

    for (const route of [
      "/",
      "/create",
      "/review",
      "/analytics",
      "/settings",
      "/profiles",
      "/security",
    ]) {
      await page.goto(route);
      const results = await new AxeBuilder({ page }).analyze();
      const critical = results.violations.filter(
        (v) => v.impact === "critical",
      );
      expect(critical).toEqual([]);
    }

    await context.close();
  });
});
