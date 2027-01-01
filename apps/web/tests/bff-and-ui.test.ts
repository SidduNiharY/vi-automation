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
import { LiveActiveRunsBanner } from "@/components/LiveActiveRunsBanner";
import { ReviewWorkbench } from "@/components/ReviewWorkbench";
import { SettingsTabs } from "@/components/SettingsTabs";
import { StudioAbWinnerForm } from "@/components/StudioAbWinnerForm";
import { StudioShell } from "@/components/StudioShell";
import { ThemeProvider } from "@/components/ThemeProvider";
import {
  forwardToInternalApi,
  resolveInternalApiOrigin,
  sanitizeUpstreamPathSegments,
} from "@/lib/bff/proxy";
import {
  fetchLiveAnalytics,
  fetchLiveEpisodes,
  fetchLiveModels,
  fetchLiveOverview,
  fetchLiveSecurity,
} from "@/lib/bff/server-client";
import {
  getStudioSnapshot,
  mintStudioConfirmationTicket,
  redeemStudioConfirmationTicket,
  resetTicketLedgerForTests,
} from "@/lib/bff/studio-data";
import { parseAllowedHosts } from "@/lib/security/guard";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

describe("BFF Proxy Forwarding, Live Hydration, Two-Step Tickets & Creator UI", () => {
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
    const fakeFetch = vi.fn(
      async (input: RequestInfo | URL, init?: RequestInit) => {
        const headers = new Headers(init?.headers);
        expect(String(input)).toBe("http://vi-api:8000/api/v1/episodes?limit=5");
        expect(headers.get("x-service-token")).toBe("internal-bff-secret");
        expect(headers.get("x-verified-owner")).toBe("siddu@tailnet.ts.net");
        expect(headers.get("cookie")).toBeNull();
        return new Response(JSON.stringify({ ok: true }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      },
    );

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
    const tmpSecret = path.join(
      os.tmpdir(),
      `vi-web-token-${process.pid}.secret`,
    );
    fs.writeFileSync(tmpSecret, "compose-mounted-secret-token\n", {
      mode: 0o600,
    });
    fs.chmodSync(tmpSecret, 0o600);

    try {
      const hosts = parseAllowedHosts({
        VI_PUBLIC_ORIGIN: "https://jarvis.tailnet.ts.net:8443",
      });
      expect(hosts.has("jarvis.tailnet.ts.net:8443")).toBe(true);

      const fakeFetch = vi.fn(
        async (_input: RequestInfo | URL, init?: RequestInit) => {
          const headers = new Headers(init?.headers);
          expect(headers.get("x-service-token")).toBe(
            "compose-mounted-secret-token",
          );
          return new Response(JSON.stringify({ ok: true }), { status: 200 });
        },
      );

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
        artifactSha256:
          "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
        action: "approve_draft",
      }),
    });
    expect((await mintTicketPost(unauthMint)).status).toBe(401);

    const unauthRedeem = new NextRequest(
      "http://127.0.0.1:18300/api/tickets/redeem",
      {
        method: "POST",
        body: JSON.stringify({
          ticketId: "tkt_0123456789abcdef",
          episodeId: "ep-2026-1226-zero-trust-sandboxes",
          artifactSha256:
            "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
          action: "approve_draft",
        }),
      },
    );
    expect((await redeemTicketPost(unauthRedeem)).status).toBe(401);

    const unauthOverview = new NextRequest(
      "http://127.0.0.1:18300/api/overview",
    );
    expect((await overviewGet(unauthOverview)).status).toBe(401);

    const unauthV1 = new NextRequest("http://127.0.0.1:18300/api/v1/episodes");
    expect(
      (
        await v1ProxyGet(unauthV1, {
          params: Promise.resolve({ path: ["episodes"] }),
        })
      ).status,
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
        const body = JSON.parse(String(init?.body ?? "{}")) as Record<
          string,
          unknown
        >;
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
            new_stage: "approved_scheduled",
            consumed_at: "2026-12-31T10:01:00Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      });

    try {
      const mintReq = new NextRequest(
        "http://127.0.0.1:18300/api/tickets/mint",
        {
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
        },
      );
      const mintRes = await mintTicketPost(mintReq);
      expect(mintRes.status).toBe(201);
      const mintJson = (await mintRes.json()) as { ticketId: string };
      expect(mintJson.ticketId).toBe("tkt_abcdef0123456789");
      expect(capturedBodies[0]).toMatchObject({
        episode_id: "ep-snake-01",
        artifact_sha256: "a".repeat(64),
        action: "approve_scheduled",
      });

      const redeemReq = new NextRequest(
        "http://127.0.0.1:18300/api/tickets/redeem",
        {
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
        },
      );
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
      {
        params: Promise.resolve({
          episodeId: "ep-stream-01",
          variant: "short_9x16_proxy",
        }),
      },
      { env: baseEnv },
    );
    expect(unauthRes.status).toBe(401);

    const badVariantReq = new NextRequest(
      "http://127.0.0.1:18300/api/media/ep-stream-01/secret_file",
      { headers: { "tailscale-user-login": "siddu@tailnet.ts.net" } },
    );
    const badVariantRes = await handleMediaProxyGet(
      badVariantReq,
      {
        params: Promise.resolve({
          episodeId: "ep-stream-01",
          variant: "secret_file",
        }),
      },
      { env: baseEnv },
    );
    expect(badVariantRes.status).toBe(400);

    const fakeFetch = vi.fn(
      async (input: RequestInfo | URL, init?: RequestInit) => {
        const headers = new Headers(init?.headers);
        expect(String(input)).toBe(
          "http://vi-api:8000/v1/media/ep-stream-01/short_9x16_proxy",
        );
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
      },
    );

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
      {
        params: Promise.resolve({
          episodeId: "ep-stream-01",
          variant: "short_9x16_proxy",
        }),
      },
      { env: baseEnv, fetchImpl: fakeFetch as unknown as typeof fetch },
    );
    expect(validRes.status).toBe(206);
    expect(validRes.headers.get("cross-origin-resource-policy")).toBe(
      "same-origin",
    );
    expect(validRes.headers.get("cache-control")).toBe("private, no-store");
    expect(validRes.headers.get("content-range")).toBe("bytes 0-3/16");

    // Phase 12 preview_voice & storyboard_grid variants are also allowlisted
    for (const previewVariant of ["preview_voice", "storyboard_grid"]) {
      const pvFetch = vi.fn(
        async (input: RequestInfo | URL) => {
          expect(String(input)).toBe(
            `http://vi-api:8000/v1/media/ep-stream-01/${previewVariant}`,
          );
          return new Response(new Uint8Array([1, 2, 3]), {
            status: 200,
            headers: {
              "Content-Type":
                previewVariant === "preview_voice" ? "audio/wav" : "image/jpeg",
            },
          });
        },
      );
      const pvReq = new NextRequest(
        `http://127.0.0.1:18300/api/media/ep-stream-01/${previewVariant}`,
        { headers: { "tailscale-user-login": "siddu@tailnet.ts.net" } },
      );
      const pvRes = await handleMediaProxyGet(
        pvReq,
        {
          params: Promise.resolve({
            episodeId: "ep-stream-01",
            variant: previewVariant,
          }),
        },
        { env: baseEnv, fetchImpl: pvFetch as unknown as typeof fetch },
      );
      expect(pvRes.status).toBe(200);
    }
  });

  it("enforces single-use ticket redemption and SHA-256 tamper seal (VSEC-35 & VSEC-38)", () => {
    const snapshot = getStudioSnapshot();
    const candidate = snapshot.reviewQueue[0]!;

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

    const receipt = redeemStudioConfirmationTicket({
      ticketId: minted.ticketId,
      episodeId: candidate.episodeId,
      artifactSha256: candidate.artifactSha256,
      action: "approve_scheduled",
      ownerLogin: "siddu@tailnet.ts.net",
      nowMs: 1_010_000,
    });
    expect(receipt.newStage).toBe("approved_scheduled");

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

  it("hydrates live episodes, analytics, and models from internal vi-api and never injects fake episodes when empty", async () => {
    const env = {
      VI_API_URL: "http://vi-api:8000",
      VI_WEB_TOKEN: "live-ssr-token",
    };

    const fakeFetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/v1/episodes")) {
        return new Response(JSON.stringify({ episodes: [] }), { status: 200 });
      }
      if (url.endsWith("/v1/analytics")) {
        return new Response(
          JSON.stringify({
            human_preferences_count: 7,
            trajectories_count: 3,
            retention_curves_count: 2,
            snapshots: [],
            template_scores: [],
            rl_progress: {
              ratings_collected: 7,
              gepa_target: 25,
              orpo_target: 100,
              layer1_active: true,
              layer2_ready: false,
              layer3_ready: false,
              recent_feedback_tags: { banger_keep: 5, weak_hook: 2 },
            },
          }),
          { status: 200 },
        );
      }
      if (url.endsWith("/v1/models")) {
        return new Response(
          JSON.stringify({
            ollama_connected: true,
            ollama_url_configured: true,
            models: [
              {
                id: "qwen3.5:4b",
                display_name: "Qwen 3.5 4B",
                role: "Story Writer",
                backend: "ollama",
                license: "Apache-2.0",
                size_gb: 3.3,
                vram_fit: "Fits 6 GB",
                installed: true,
                status: "available_in_ollama",
                detail: "Loaded in Ollama",
              },
            ],
          }),
          { status: 200 },
        );
      }
      if (url.endsWith("/v1/overview")) {
        return new Response(
          JSON.stringify({
            tier: "free_local",
            allow_cloud_ai: false,
            tailscale_funnel_enabled: false,
            queued_episodes: 0,
            active_jobs_count: 1,
            episodes: [],
            recent_jobs: [],
            nvme_free_gb: 58.2,
            nvme_total_gb: 512,
            nvme_hard_stop_gb: 25,
            gpu_blackout_active: false,
          }),
          { status: 200 },
        );
      }
      return new Response(
        JSON.stringify({
          allow_cloud_ai: false,
          nvme_free_gb: 58.2,
          gpu_blackout_active: false,
          ollama_connected: true,
          allow_cloud_ai_domains_count: 0,
        }),
        { status: 200 },
      );
    });

    const epRes = await fetchLiveEpisodes("siddu@tailnet.ts.net", {
      env,
      fetchImpl: fakeFetch as unknown as typeof fetch,
    });
    expect(epRes.liveConnected).toBe(true);
    expect(epRes.episodes).toEqual([]);

    const analyticsRes = await fetchLiveAnalytics("siddu@tailnet.ts.net", {
      env,
      fetchImpl: fakeFetch as unknown as typeof fetch,
    });
    expect(analyticsRes.rlProgress.ratingsCollected).toBe(7);
    expect(analyticsRes.rlProgress.recentFeedbackTags.banger_keep).toBe(5);

    const modelsRes = await fetchLiveModels("siddu@tailnet.ts.net", {
      env,
      fetchImpl: fakeFetch as unknown as typeof fetch,
    });
    expect(modelsRes.ollamaConnected).toBe(true);
    expect(modelsRes.models[0]?.id).toBe("qwen3.5:4b");

    const overviewRes = await fetchLiveOverview("siddu@tailnet.ts.net", {
      env,
      fetchImpl: fakeFetch as unknown as typeof fetch,
    });
    expect(overviewRes.activeJobsCount).toBe(1);
    expect(overviewRes.nvmeFreeGb).toBe(58.2);

    const secRes = await fetchLiveSecurity("siddu@tailnet.ts.net", {
      env,
      fetchImpl: fakeFetch as unknown as typeof fetch,
    });
    expect(secRes.ollamaConnected).toBe(true);
    expect(secRes.allowCloudAiDomainsCount).toBe(0);
  });

  it("parses exact live api/app.py + pipeline_runner.py episode JSON shapes (qa_layers, license_ledger, duration_sec, fps, boolean disclosure)", async () => {
    const env = {
      VI_API_URL: "http://vi-api:8000",
      VI_WEB_TOKEN: "live-ssr-token",
    };

    const livePayload = {
      episodes: [
        {
          episode_id: "ep-20261231-ab12cd34",
          title: "How Local 60fps Video Rendering Works on 6 GB VRAM",
          channel_profile_id: "tech_ai_explainers",
          stage: "awaiting_ticket",
          status: "awaiting_ticket",
          artifact_sha256: "b".repeat(64),
          formats: ["youtube_short"],
          visual_grammars: ["hyperframes_kinetic", "editorial_ui_frame"],
          qa_layers: [
            {
              layer: "render_integrity",
              passed: true,
              detail: "60fps CFR MP4 verified (31.4s)",
            },
            {
              layer: "visual_qa_vlm",
              passed: true,
              detail: "gemma4:e2b-it-qat checked 6 scenes",
            },
          ],
          license_ledger: [
            {
              asset: "narration_voice",
              license_code: "Apache-2.0",
              commercial_cleared: true,
            },
            {
              asset_id: "bgm-bed-01",
              source_platform: "procedural_ffmpeg",
              license_code: "ORIGINAL",
              commercial_cleared: true,
            },
          ],
          synthetic_media_disclosure: true,
          contains_synthetic_media: true,
          duration_sec: 31.4,
          fps: 60,
          media_availability: {
            short_9x16_proxy: true,
            long_16x9_proxy: false,
            short_9x16_master: true,
            review_beats: true,
            review_phone: true,
          },
          created_at: "2026-12-31T06:00:00Z",
        },
      ],
    };

    const fakeFetch = vi.fn(
      async () => new Response(JSON.stringify(livePayload), { status: 200 }),
    );

    const { episodes } = await fetchLiveEpisodes("siddu@tailnet.ts.net", {
      env,
      fetchImpl: fakeFetch as unknown as typeof fetch,
    });

    expect(episodes).toHaveLength(1);
    const ep = episodes[0]!;
    expect(ep.formats.short9x16.durationSec).toBe(31.4);
    expect(ep.formats.short9x16.fps).toBe(60);
    expect(ep.qaLayers[0]?.title).toBe("Render Integrity");
    expect(ep.qaLayers[0]?.summary).toBe("60fps CFR MP4 verified (31.4s)");
    expect(ep.qaLayers[0]?.metrics).toBe("60fps CFR MP4 verified (31.4s)");
    expect(ep.qaLayers[1]?.title).toBe("Visual Qa Vlm");
    expect(ep.licenseLedger[0]?.assetId).toBe("narration_voice");
    expect(ep.licenseLedger[0]?.sourceOrModel).toBe("Narration Voice");
    expect(ep.licenseLedger[1]?.assetId).toBe("bgm-bed-01");
    expect(ep.licenseLedger[1]?.sourceOrModel).toBe("procedural_ffmpeg");
    expect(ep.syntheticMediaDisclosure.containsRealisticSyntheticMedia).toBe(
      true,
    );
    expect(ep.syntheticMediaDisclosure.youtubeContainsSyntheticMedia).toBe(true);
    expect(ep.mediaAvailability.short_9x16_proxy).toBe(true);
  });

  it("renders 4-tab Light/Dark Creator UI cleanly with empty-state & real-media safety, zero dangerouslySetInnerHTML, and zero inline style={{}}", () => {
    const snapshot = getStudioSnapshot(false);

    // 1. ReviewWorkbench empty state (never renders broken <video> when 0 episodes exist)
    const emptyReviewHtml = renderToStaticMarkup(
      createElement(
        ThemeProvider,
        {
          initialTheme: "light",
          children: createElement(StudioShell, {
            activeNav: "videos",
            tierMode: snapshot.tierMode,
            allowCloudAi: snapshot.allowCloudAi,
            ownerLogin: "siddu@tailnet.ts.net",
            children: createElement(ReviewWorkbench, {
              initialCandidates: [],
            }),
          }),
        },
      ),
    );
    expect(emptyReviewHtml).toContain("Home");
    expect(emptyReviewHtml).toContain("Videos");
    expect(emptyReviewHtml).toContain("Performance");
    expect(emptyReviewHtml).toContain("Settings");
    expect(emptyReviewHtml).toContain("Free Local AI · $0");
    expect(emptyReviewHtml).toContain("Switch to Dark");
    expect(emptyReviewHtml).toContain("No finished videos yet");
    expect(emptyReviewHtml).toContain("Create Your First Video");
    expect(emptyReviewHtml).not.toContain("<video");

    // 2. ReviewWorkbench with live mediaAvailability renders <video> + plain-English cards + Security Details drawer
    const realEp = {
      ...snapshot.reviewQueue[0]!,
      mediaAvailability: {
        short_9x16_proxy: true,
        long_16x9_proxy: false,
        short_9x16_master: true,
        review_beats: true,
        review_phone: true,
      },
    };
    const populatedReviewHtml = renderToStaticMarkup(
      createElement(
        ThemeProvider,
        {
          initialTheme: "dark",
          children: createElement(StudioShell, {
            activeNav: "videos",
            tierMode: snapshot.tierMode,
            allowCloudAi: snapshot.allowCloudAi,
            ownerLogin: "siddu@tailnet.ts.net",
            children: createElement(ReviewWorkbench, {
              initialCandidates: [realEp],
            }),
          }),
        },
      ),
    );
    expect(populatedReviewHtml).toContain("<video");
    expect(populatedReviewHtml).toContain("/api/media/");
    expect(populatedReviewHtml).toContain("Help AI Improve");
    expect(populatedReviewHtml).toContain("Approve &amp; Publish");
    expect(populatedReviewHtml).toContain("Save as YouTube Draft");
    expect(populatedReviewHtml).toContain("Schedule Auto-Post");
    expect(populatedReviewHtml).toContain("Reject Video");
    expect(populatedReviewHtml).toContain("Security Details");
    expect(populatedReviewHtml).toContain(realEp.artifactSha256);

    // 2a. ReviewWorkbench displays Studio Style & Viral Score pills when present
    const cinemaEp = {
      ...realEp,
      studioStyle: "zack_3d" as const,
      viralCriticScore: 89,
    };
    const cinemaReviewHtml = renderToStaticMarkup(
      createElement(ReviewWorkbench, {
        initialCandidates: [cinemaEp],
      }),
    );
    expect(cinemaReviewHtml).toContain("Zack D. 3D");
    expect(cinemaReviewHtml).toContain("Viral Score 89/100");

    // 2b. ReviewWorkbench honors initialSelectedEpisodeId from /review?episode=<id>
    const secondEp = {
      ...snapshot.reviewQueue[1]!,
      mediaAvailability: {
        short_9x16_proxy: false,
        long_16x9_proxy: true,
        short_9x16_master: false,
        review_beats: false,
        review_phone: false,
      },
    };
    const targetedReviewHtml = renderToStaticMarkup(
      createElement(ReviewWorkbench, {
        initialCandidates: [realEp, secondEp],
        initialSelectedEpisodeId: secondEp.episodeId,
      }),
    );
    expect(targetedReviewHtml).toContain(secondEp.title);
    expect(targetedReviewHtml).toContain(
      `/api/media/${encodeURIComponent(secondEp.episodeId)}/long_16x9_proxy`,
    );

    // 3. Guided 4-Step Create Wizard renders Step 1 cleanly with plain-English headings
    const createHtml = renderToStaticMarkup(
      createElement(
        ThemeProvider,
        {
          children: createElement(ConceptStudio, {
            initialConcepts: snapshot.concepts,
            initialJobs: snapshot.recentJobs,
            allowCloudAi: false,
            inGpuBlackout: false,
          }),
        },
      ),
    );
    expect(createHtml).toContain("Pick Your Topic");
    expect(createHtml).toContain("What should your video be about?");
    expect(createHtml).toContain("Trending Ideas");
    expect(createHtml).toContain("TechRadar Vault");
    expect(createHtml).toContain("Story Ideas");
    expect(createHtml).toContain("Next Step");

    // 3b. Active generating job immediately displays top progress banner on /create and on Home LiveActiveRunsBanner
    const runningJob = {
      jobId: "job-live-render-01",
      episodeId: "ep-20261231-live0001",
      channelProfileId: "tech_ai_explainers" as const,
      sourceKind: "custom_prompt" as const,
      conceptTitle: "Why 60fps Local Video Feels Instant",
      status: "running" as const,
      currentStage: "render_60fps",
      selectedHookIdx: 0,
      createdAtIso: new Date().toISOString(),
    };
    const createWithRunningHtml = renderToStaticMarkup(
      createElement(
        ThemeProvider,
        {
          children: createElement(ConceptStudio, {
            initialConcepts: snapshot.concepts,
            initialJobs: [runningJob],
            allowCloudAi: false,
            inGpuBlackout: false,
          }),
        },
      ),
    );
    expect(createWithRunningHtml).toContain(
      "Step 5 of 6: Rendering 60fps cinema video...",
    );
    expect(createWithRunningHtml).toContain("View Progress");
    expect(createWithRunningHtml).toContain("w-[84%]");

    const homeBannerHtml = renderToStaticMarkup(
      createElement(LiveActiveRunsBanner, {
        initialJobs: [runningJob],
      }),
    );
    expect(homeBannerHtml).toContain(
      "Step 5 of 6: Rendering 60fps cinema video...",
    );
    expect(homeBannerHtml).toContain("Elapsed:");
    expect(homeBannerHtml).toContain("w-[84%]");

    // 3c. Preview Ready (awaiting_cinema_approval) displays Home CTA & job progress
    const previewReadyJob = {
      ...runningJob,
      jobId: "job-cinema-preview-01",
      status: "awaiting_cinema_approval" as const,
      currentStage: "storyboard_preview",
      studioStyle: "zack_3d" as const,
      productionMode: "preview_first" as const,
      viralCriticScore: 88,
      previewReady: true,
    };
    const previewHomeHtml = renderToStaticMarkup(
      createElement(LiveActiveRunsBanner, {
        initialJobs: [previewReadyJob],
      }),
    );
    expect(previewHomeHtml).toContain("Preview Ready — Review Storyboard");
    expect(previewHomeHtml).toContain("Viral Score 88/100");

    const previewCreateHtml = renderToStaticMarkup(
      createElement(
        ThemeProvider,
        {
          children: createElement(ConceptStudio, {
            initialConcepts: snapshot.concepts,
            initialJobs: [previewReadyJob],
            allowCloudAi: false,
            inGpuBlackout: false,
          }),
        },
      ),
    );
    expect(previewCreateHtml).toContain("Preview Ready — Check &amp; Approve");
    expect(previewCreateHtml).toContain("Review Preview");

    // 4. SettingsTabs renders all 4 sub-tabs cleanly
    const settingsHtml = renderToStaticMarkup(
      createElement(SettingsTabs, {
        initialTab: "models",
        securityData: {
          liveConnected: true,
          tierMode: "free_local",
          allowCloudAi: false,
          tailscaleFunnelEnabled: false,
          nvmeFreeGb: 58.2,
          nvmeTotalGb: 512,
          nvmeHardStopGb: 25,
          gpuBlackoutActive: false,
          ollamaConnected: true,
          allowCloudAiDomainsCount: 0,
          profiles: snapshot.profiles,
          securityControls: snapshot.securityControls,
          squidEgress: snapshot.squidEgress,
          oauthTokens: snapshot.oauthTokens,
        },
        modelsData: {
          liveConnected: true,
          ollamaConnected: true,
          ollamaUrlConfigured: true,
          models: [
            {
              id: "kokoro-82m-v1.0-onnx",
              displayName: "Kokoro-82M ONNX",
              role: "Multi-Speaker Narration",
              backend: "onnx",
              license: "Apache-2.0",
              sizeGb: 0.35,
              vramFit: "Fast on CPU/GPU",
              storageTier: "internal_nvme",
              installed: false,
              status: "not_installed",
              detail: "Pull locally",
            },
            {
              id: "wan2.2-ti2v-5b-q4",
              displayName: "Wan 2.2 (5B)",
              role: "Selective Local Hero Motion Shots",
              backend: "gguf",
              license: "Apache-2.0",
              sizeGb: 7.0,
              vramFit: "External SSD + BlockSwap",
              storageTier: "external_ssd",
              installed: false,
              status: "not_installed",
              detail: "External SSD tier",
            },
          ],
        },
      }),
    );
    expect(settingsHtml).toContain("Channels");
    expect(settingsHtml).toContain("Models &amp; AI Mode");
    expect(settingsHtml).toContain("GPU Schedule");
    expect(settingsHtml).toContain("Security Checks");
    expect(settingsHtml).toContain("Internal NVMe — Fits on jarvis");
    expect(settingsHtml).toContain("External SSD Optional Tier");
    expect(settingsHtml).toContain("Kokoro-82M ONNX");
    expect(settingsHtml).toContain("Wan 2.2 (5B)");
    expect(settingsHtml).toContain("Copy Pull");

    // 5. StudioAbWinnerForm renders plain-English form
    const abFormHtml = renderToStaticMarkup(createElement(StudioAbWinnerForm));
    expect(abFormHtml).toContain("Record YouTube A/B Winner");

    // 6. Strict CSP static source scan: 0 dangerouslySetInnerHTML & 0 inline style={{}}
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
            expect(content, `dangerouslySetInnerHTML found in ${full}`).not.toContain(
              "dangerouslySetInnerHTML",
            );
            expect(content, `inline style={{ found in ${full}`).not.toMatch(
              /style=\{\{/,
            );
          }
        }
      }
    }
  });
});
