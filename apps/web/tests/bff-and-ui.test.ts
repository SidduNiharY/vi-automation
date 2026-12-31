import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { NextRequest } from "next/server";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { POST as macPost } from "@/app/api/mac/[...path]/route";
import { handleMediaProxyGet } from "@/app/api/media/[episodeId]/[variant]/route";
import { GET as overviewGet } from "@/app/api/overview/route";
import { POST as mintTicketPost } from "@/app/api/tickets/mint/route";
import { POST as redeemTicketPost } from "@/app/api/tickets/redeem/route";
import { GET as v1ProxyGet } from "@/app/api/v1/[...path]/route";
import { ConceptStudio } from "@/components/ConceptStudio";
import { ReviewWorkbench } from "@/components/ReviewWorkbench";
import { StudioAbWinnerForm } from "@/components/StudioAbWinnerForm";
import { StudioShell } from "@/components/StudioShell";
import {
  forwardToInternalApi,
  resolveInternalApiOrigin,
  sanitizeUpstreamPathSegments,
} from "@/lib/bff/proxy";
import {
  getStudioSnapshot,
  mintStudioConfirmationTicket,
  redeemStudioConfirmationTicket,
  resetTicketLedgerForTests,
} from "@/lib/bff/studio-data";
import { parseAllowedHosts } from "@/lib/security/guard";

describe("BFF Proxy Forwarding, Two-Step Tickets & Production UI Components", () => {
  beforeEach(() => {
    resetTicketLedgerForTests();
  });

  it("restricts VI_API_URL strictly to approved internal origins and blocks path traversal", () => {
    expect(resolveInternalApiOrigin({ VI_API_URL: "http://vi-api:8000" })).toBe(
      "http://vi-api:8000",
    );
    expect(() =>
      resolveInternalApiOrigin({ VI_API_URL: "https://evil.example.com" }),
    ).toThrow(/Unapproved VI_API_URL/);

    expect(sanitizeUpstreamPathSegments(["episodes", "ep-01"])).toBe(
      "episodes/ep-01",
    );
    expect(() => sanitizeUpstreamPathSegments(["..", "secrets"])).toThrow(
      /Disallowed path traversal/,
    );
  });

  it("forwards internal BFF calls to vi-api:8000 with X-Service-Token and strips client cookies", async () => {
    const fakeFetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const headers = new Headers(init?.headers);
      expect(String(input)).toBe("http://vi-api:8000/api/v1/episodes?limit=5");
      expect(headers.get("x-service-token")).toBe("internal-bff-secret");
      expect(headers.get("x-verified-owner")).toBe("siddu@tailnet.ts.net");
      expect(headers.get("cookie")).toBeNull();
      return new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });

    const res = await forwardToInternalApi({
      upstreamPath: "/api/v1/episodes",
      queryString: "limit=5",
      method: "GET",
      ownerLogin: "siddu@tailnet.ts.net",
      env: {
        VI_API_URL: "http://vi-api:8000",
        VI_WEB_SERVICE_TOKEN: "internal-bff-secret",
      },
      fetchImpl: fakeFetch as unknown as typeof fetch,
    });

    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ ok: true });
  });

  it("supports compose.yaml VI_WEB_TOKEN_FILE and VI_PUBLIC_ORIGIN alignment", async () => {
    const tmpSecret = path.join(os.tmpdir(), `vi-web-token-${process.pid}.secret`);
    fs.writeFileSync(tmpSecret, "compose-mounted-secret-token\n", { mode: 0o600 });
    fs.chmodSync(tmpSecret, 0o600);

    try {
      const hosts = parseAllowedHosts({
        VI_PUBLIC_ORIGIN: "https://jarvis.tailnet.ts.net:8443",
      });
      expect(hosts.has("jarvis.tailnet.ts.net:8443")).toBe(true);

      const fakeFetch = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
        const headers = new Headers(init?.headers);
        expect(headers.get("x-service-token")).toBe("compose-mounted-secret-token");
        return new Response(JSON.stringify({ ok: true }), { status: 200 });
      });

      const res = await forwardToInternalApi({
        upstreamPath: "/api/v1/health",
        method: "GET",
        ownerLogin: "siddu@tailnet.ts.net",
        env: {
          VI_API_URL: "http://vi-api:8000",
          VI_WEB_TOKEN_FILE: tmpSecret,
        },
        fetchImpl: fakeFetch as unknown as typeof fetch,
      });
      expect(res.status).toBe(200);
    } finally {
      fs.rmSync(tmpSecret, { force: true });
    }
  });

  it("fails closed with 401 inside route handlers when verified Tailscale identity is absent", async () => {
    vi.stubEnv("VI_OWNER_LOGIN", "siddu@tailnet.ts.net");
    vi.stubEnv("VI_DEV_ALLOW_LOCAL_AUTH", "false");

    const unauthMint = new NextRequest("http://127.0.0.1:18300/api/tickets/mint", {
      method: "POST",
      body: JSON.stringify({
        episodeId: "ep-2026-1226-zero-trust-sandboxes",
        artifactSha256: "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
        action: "approve_draft",
      }),
    });
    expect((await mintTicketPost(unauthMint)).status).toBe(401);

    const unauthRedeem = new NextRequest("http://127.0.0.1:18300/api/tickets/redeem", {
      method: "POST",
      body: JSON.stringify({
        ticketId: "tkt_0123456789abcdef",
        episodeId: "ep-2026-1226-zero-trust-sandboxes",
        artifactSha256: "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
        action: "approve_draft",
      }),
    });
    expect((await redeemTicketPost(unauthRedeem)).status).toBe(401);

    const unauthOverview = new NextRequest("http://127.0.0.1:18300/api/overview");
    expect((await overviewGet(unauthOverview)).status).toBe(401);

    const unauthV1 = new NextRequest("http://127.0.0.1:18300/api/v1/episodes");
    expect(
      (await v1ProxyGet(unauthV1, { params: Promise.resolve({ path: ["episodes"] }) }))
        .status,
    ).toBe(401);

    vi.unstubAllEnvs();
  });

  it("blocks /api/mac/publish* bypass attempts even with valid Mac credentials (VSEC-35)", async () => {
    vi.stubEnv("VI_OWNER_LOGIN", "siddu@tailnet.ts.net");
    vi.stubEnv("VI_MAC_API_TOKEN", "valid-mac-token-1234567890");

    const req = new NextRequest(
      "https://jarvis.tailnet.ts.net:8443/api/mac/publish/force",
      {
        method: "POST",
        headers: {
          host: "jarvis.tailnet.ts.net:8443",
          "tailscale-user-login": "siddu@tailnet.ts.net",
          "x-service-token": "valid-mac-token-1234567890",
        },
        body: JSON.stringify({ episodeId: "ep-1" }),
      },
    );

    const res = await macPost(req, {
      params: Promise.resolve({ path: ["publish", "force"] }),
    });
    expect(res.status).toBe(403);
    vi.unstubAllEnvs();
  });

  it("translates camelCase ticket payloads to snake_case when forwarding to vi-api", async () => {
    vi.stubEnv("VI_OWNER_LOGIN", "siddu@tailnet.ts.net");
    vi.stubEnv("VI_API_URL", "http://vi-api:8000");
    vi.stubEnv("VI_WEB_TOKEN", "bff-internal-secret");
    vi.stubEnv("VI_BFF_STANDALONE_FALLBACK", "false");

    const capturedBodies: Record<string, unknown>[] = [];
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(async (input, init) => {
        const url = String(input);
        const body = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        capturedBodies.push(body);
        if (url.endsWith("/api/v1/tickets/mint")) {
          return new Response(
            JSON.stringify({
              ticket_id: "tkt_abcdef0123456789",
              episode_id: body.episode_id,
              artifact_sha256: body.artifact_sha256,
              action: body.action,
              expires_at: "2026-12-31T10:00:00Z",
              single_use: true,
            }),
            { status: 201, headers: { "Content-Type": "application/json" } },
          );
        }
        return new Response(
          JSON.stringify({
            receipt_id: "rcpt_012345",
            ticket_id: body.ticket_id,
            episode_id: body.episode_id,
            status: "approved",
            consumed_at: "2026-12-31T10:01:00Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      });

    try {
      const mintReq = new NextRequest("http://127.0.0.1:18300/api/tickets/mint", {
        method: "POST",
        headers: {
          "tailscale-user-login": "siddu@tailnet.ts.net",
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          episodeId: "ep-snake-01",
          artifactSha256: "a".repeat(64),
          action: "approve_scheduled",
        }),
      });
      const mintRes = await mintTicketPost(mintReq);
      expect(mintRes.status).toBe(201);
      const mintJson = (await mintRes.json()) as { ticketId: string };
      expect(mintJson.ticketId).toBe("tkt_abcdef0123456789");
      expect(capturedBodies[0]).toMatchObject({
        episode_id: "ep-snake-01",
        artifact_sha256: "a".repeat(64),
        action: "approve_scheduled",
      });

      const redeemReq = new NextRequest("http://127.0.0.1:18300/api/tickets/redeem", {
        method: "POST",
        headers: {
          "tailscale-user-login": "siddu@tailnet.ts.net",
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          ticketId: "tkt_abcdef0123456789",
          episodeId: "ep-snake-01",
          artifactSha256: "a".repeat(64),
          action: "approve_scheduled",
        }),
      });
      const redeemRes = await redeemTicketPost(redeemReq);
      expect(redeemRes.status).toBe(200);
      const redeemJson = (await redeemRes.json()) as { newStage: string };
      expect(redeemJson.newStage).toBe("approved_scheduled");
      expect(capturedBodies[1]).toMatchObject({
        ticket_id: "tkt_abcdef0123456789",
        episode_id: "ep-snake-01",
        artifact_sha256: "a".repeat(64),
        action: "approve_scheduled",
      });
    } finally {
      fetchSpy.mockRestore();
      vi.unstubAllEnvs();
    }
  });

  it("enforces Tailscale auth (401), allowlist (400), and pipes Range 206 stream on /api/media/*", async () => {
    const baseEnv = {
      VI_OWNER_LOGIN: "siddu@tailnet.ts.net",
      VI_DEV_ALLOW_LOCAL_AUTH: "false",
      VI_API_URL: "http://vi-api:8000",
      VI_WEB_TOKEN: "bff-media-secret",
    };

    const unauthReq = new NextRequest(
      "http://127.0.0.1:18300/api/media/ep-stream-01/short_9x16_proxy",
    );
    const unauthRes = await handleMediaProxyGet(
      unauthReq,
      { params: Promise.resolve({ episodeId: "ep-stream-01", variant: "short_9x16_proxy" }) },
      { env: baseEnv },
    );
    expect(unauthRes.status).toBe(401);

    const badVariantReq = new NextRequest(
      "http://127.0.0.1:18300/api/media/ep-stream-01/secret_file",
      { headers: { "tailscale-user-login": "siddu@tailnet.ts.net" } },
    );
    const badVariantRes = await handleMediaProxyGet(
      badVariantReq,
      { params: Promise.resolve({ episodeId: "ep-stream-01", variant: "secret_file" }) },
      { env: baseEnv },
    );
    expect(badVariantRes.status).toBe(400);

    const fakeFetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const headers = new Headers(init?.headers);
      expect(String(input)).toBe("http://vi-api:8000/v1/media/ep-stream-01/short_9x16_proxy");
      expect(headers.get("range")).toBe("bytes=0-15");
      expect(headers.get("x-service-token")).toBe("bff-media-secret");
      expect(headers.get("x-verified-owner")).toBe("siddu@tailnet.ts.net");
      return new Response(new Uint8Array([0, 1, 2, 3]), {
        status: 206,
        headers: {
          "Content-Type": "video/mp4",
          "Content-Range": "bytes 0-3/16",
          "Accept-Ranges": "bytes",
        },
      });
    });

    const validReq = new NextRequest(
      "http://127.0.0.1:18300/api/media/ep-stream-01/short_9x16_proxy",
      {
        headers: {
          "tailscale-user-login": "siddu@tailnet.ts.net",
          range: "bytes=0-15",
        },
      },
    );
    const validRes = await handleMediaProxyGet(
      validReq,
      { params: Promise.resolve({ episodeId: "ep-stream-01", variant: "short_9x16_proxy" }) },
      { env: baseEnv, fetchImpl: fakeFetch as unknown as typeof fetch },
    );
    expect(validRes.status).toBe(206);
    expect(validRes.headers.get("cross-origin-resource-policy")).toBe("same-origin");
    expect(validRes.headers.get("cache-control")).toBe("private, no-store");
    expect(validRes.headers.get("content-range")).toBe("bytes 0-3/16");
  });

  it("enforces single-use ticket redemption and SHA-256 tamper seal (VSEC-35 & VSEC-38)", () => {
    const snapshot = getStudioSnapshot();
    const candidate = snapshot.reviewQueue[0]!;

    // Reject tamper on mint
    expect(() =>
      mintStudioConfirmationTicket({
        episodeId: candidate.episodeId,
        artifactSha256: "0".repeat(64),
        action: "approve_draft",
        ownerLogin: "siddu@tailnet.ts.net",
      }),
    ).toThrow(/VSEC-38/);

    const minted = mintStudioConfirmationTicket({
      episodeId: candidate.episodeId,
      artifactSha256: candidate.artifactSha256,
      action: "approve_scheduled",
      ownerLogin: "siddu@tailnet.ts.net",
      nowMs: 1_000_000,
    });

    // Reject 1-byte SHA-256 drift between mint and redeem
    expect(() =>
      redeemStudioConfirmationTicket({
        ticketId: minted.ticketId,
        episodeId: candidate.episodeId,
        artifactSha256: "f".repeat(64),
        action: "approve_scheduled",
        ownerLogin: "siddu@tailnet.ts.net",
        nowMs: 1_005_000,
      }),
    ).toThrow(/VSEC-38 CRITICAL/);

    // First valid redemption succeeds
    const receipt = redeemStudioConfirmationTicket({
      ticketId: minted.ticketId,
      episodeId: candidate.episodeId,
      artifactSha256: candidate.artifactSha256,
      action: "approve_scheduled",
      ownerLogin: "siddu@tailnet.ts.net",
      nowMs: 1_010_000,
    });
    expect(receipt.newStage).toBe("approved_scheduled");

    // Second redemption of the same ticket fails (single-use)
    expect(() =>
      redeemStudioConfirmationTicket({
        ticketId: minted.ticketId,
        episodeId: candidate.episodeId,
        artifactSha256: candidate.artifactSha256,
        action: "approve_scheduled",
        ownerLogin: "siddu@tailnet.ts.net",
        nowMs: 1_011_000,
      }),
    ).toThrow(/already consumed/);
  });

  it("renders StudioShell and ReviewWorkbench cleanly with zero dangerouslySetInnerHTML", () => {
    const snapshot = getStudioSnapshot(false);
    const html = renderToStaticMarkup(
      createElement(
        StudioShell,
        {
          activeNav: "review",
          tierMode: snapshot.tierMode,
          allowCloudAi: snapshot.allowCloudAi,
          ownerLogin: "siddu@tailnet.ts.net",
          children: createElement(ReviewWorkbench, {
            initialCandidates: snapshot.reviewQueue,
          }),
        },
      ),
    );

    expect(html).toContain("TIER 1 · free_local ($0 API · CLOUD OFF)");
    expect(html).toContain("Funnel: OFF (VSEC-01)");
    expect(html).toContain("Approve Draft");
    expect(html).toContain("Approve Scheduled");
    expect(html).toContain("Reject");
    expect(html).toContain("VSEC-39 Commercial License");
    expect(html).toContain(snapshot.reviewQueue[0]!.artifactSha256);
    expect(html).toContain("RL Signal &amp; Pairwise A/B Feedback");
    expect(html).toContain("/api/media/");

    // ConceptStudio & StudioAbWinnerForm SSR cleanly with Create nav link
    const conceptHtml = renderToStaticMarkup(
      createElement(
        StudioShell,
        {
          activeNav: "create",
          tierMode: snapshot.tierMode,
          allowCloudAi: snapshot.allowCloudAi,
          ownerLogin: "siddu@tailnet.ts.net",
          children: createElement(ConceptStudio, {
            initialConcepts: snapshot.concepts,
            initialJobs: snapshot.recentJobs,
            allowCloudAi: snapshot.allowCloudAi,
            inGpuBlackout: false,
          }),
        },
      ),
    );
    expect(conceptHtml).toContain("Trending Clusters");
    expect(conceptHtml).toContain("TechRadar Vault");
    expect(conceptHtml).toContain("Sci-Fi Lore");
    expect(conceptHtml).toContain("Custom Prompt &amp; URL");
    expect(conceptHtml).toContain("Best-of-5 Hook Picker");
    expect(conceptHtml).toContain("/create");

    const abFormHtml = renderToStaticMarkup(createElement(StudioAbWinnerForm));
    expect(abFormHtml).toContain("Record YouTube Studio Test &amp; Compare Winner");

    // Static source scan ensuring zero raw dangerouslySetInnerHTML across apps/web/{app,components,lib}
    const scanDirs = ["app", "components", "lib"];
    for (const dir of scanDirs) {
      const root = path.resolve(__dirname, "..", dir);
      const stack = [root];
      while (stack.length > 0) {
        const current = stack.pop()!;
        for (const entry of fs.readdirSync(current, { withFileTypes: true })) {
          const full = path.join(current, entry.name);
          if (entry.isDirectory()) {
            stack.push(full);
          } else if (entry.name.endsWith(".ts") || entry.name.endsWith(".tsx")) {
            const content = fs.readFileSync(full, "utf8");
            expect(content).not.toContain("dangerouslySetInnerHTML");
          }
        }
      }
    }
  });
});
