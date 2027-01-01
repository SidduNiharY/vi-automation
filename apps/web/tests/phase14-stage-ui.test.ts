import { NextRequest } from "next/server";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { GET as blockingProxyGet } from "@/app/api/studio/episodes/[episodeId]/blocking/route";
import { ConceptStudio } from "@/components/ConceptStudio";
import { ReviewWorkbench } from "@/components/ReviewWorkbench";
import { ThemeProvider } from "@/components/ThemeProvider";
import {
  fetchEpisodeStageBlocking,
  formatBlockingToken,
  normalizeStageBlocking,
} from "@/lib/api-client";
import { getStudioSnapshot } from "@/lib/bff/studio-data";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

describe("Phase 14 3D Character & Scene Studio BFF Route, Client & UI", () => {
  it("enforces Tailscale auth (401), episodeId validation (400), and forwards /api/studio/episodes/[id]/blocking", async () => {
    vi.stubEnv("VI_OWNER_LOGIN", "siddu@tailnet.ts.net");
    vi.stubEnv("VI_DEV_ALLOW_LOCAL_AUTH", "false");
    vi.stubEnv("VI_API_URL", "http://vi-api:8000");
    vi.stubEnv("VI_WEB_TOKEN", "p14-bff-secret");

    const unauthReq = new NextRequest(
      "http://127.0.0.1:18300/api/studio/episodes/ep-p14-01/blocking",
    );
    expect(
      (
        await blockingProxyGet(unauthReq, {
          params: Promise.resolve({ episodeId: "ep-p14-01" }),
        })
      ).status,
    ).toBe(401);

    const badIdReq = new NextRequest(
      "http://127.0.0.1:18300/api/studio/episodes/..bad/blocking",
      { headers: { "tailscale-user-login": "siddu@tailnet.ts.net" } },
    );
    expect(
      (
        await blockingProxyGet(badIdReq, {
          params: Promise.resolve({ episodeId: "..bad" }),
        })
      ).status,
    ).toBe(400);

    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            schema_version: "3.0",
            episode_id: "ep-p14-01",
            studio_style: "explainer_3d",
            shots: [
              {
                beat_id: "b01",
                set_id: "set_world_map_aerial",
                camera_shot_type: "aerial_chase",
                camera_motion: "dolly_track",
                characters: [],
              },
            ],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );

    try {
      const okReq = new NextRequest(
        "http://127.0.0.1:18300/api/studio/episodes/ep-p14-01/blocking",
        { headers: { "tailscale-user-login": "siddu@tailnet.ts.net" } },
      );
      const okRes = await blockingProxyGet(okReq, {
        params: Promise.resolve({ episodeId: "ep-p14-01" }),
      });
      expect(okRes.status).toBe(200);
      const data = (await okRes.json()) as { studio_style: string };
      expect(data.studio_style).toBe("explainer_3d");
    } finally {
      fetchSpy.mockRestore();
      vi.unstubAllEnvs();
    }
  });

  it("normalizes stage_blocking.json and fails soft on 404 in fetchEpisodeStageBlocking", async () => {
    const parsed = normalizeStageBlocking({
      schema_version: "3.0",
      episode_id: "ep-p14-story",
      title: "The Surprise Gift Contest",
      studio_style: "character_story_3d",
      fps: 24,
      shots: [
        {
          beat_id: "b01",
          start_s: 0.0,
          end_s: 2.8,
          set_id: "set_living_room_warm",
          camera_shot_type: "ots_right",
          camera_motion: "slow_push_in",
          audio_track_ref: "beat_b01.wav",
          characters: [
            {
              character_id: "char_a",
              rig: "stylized_male_a",
              action_clip: "hand_over_object",
              speaks: true,
            },
          ],
        },
      ],
    });
    expect(parsed).not.toBeNull();
    expect(parsed!.shots[0]?.characters[0]?.actorId).toBe("char_a");
    expect(parsed!.shots[0]?.lipSyncActive).toBe(true);
    expect(formatBlockingToken(parsed!.shots[0]!.setId)).toBe(
      "Living Room Warm",
    );

    const notFoundFetch = vi.fn(
      async () => new Response(JSON.stringify({ detail: "not found" }), { status: 404 }),
    );
    const missing = await fetchEpisodeStageBlocking(
      "ep-missing",
      notFoundFetch as unknown as typeof fetch,
    );
    expect(missing).toBeNull();
  });

  it("renders Shot-by-Shot 3D Blocking Table in ReviewWorkbench and clean ConceptStudio SSR", () => {
    const snapshot = getStudioSnapshot(false);
    const ep = {
      ...snapshot.reviewQueue[0]!,
      studioStyle: "character_story_3d" as const,
      mediaAvailability: {
        short_9x16_proxy: true,
        long_16x9_proxy: false,
        short_9x16_master: true,
        review_beats: true,
        review_phone: true,
      },
    };
    const blocking = normalizeStageBlocking({
      schema_version: "3.0",
      episode_id: ep.episodeId,
      title: ep.title,
      studio_style: "character_story_3d",
      shots: [
        {
          beat_id: "b01",
          start_s: 0,
          end_s: 2.5,
          set_id: "set_living_room_warm",
          camera_shot_type: "ots_right",
          camera_motion: "slow_push_in",
          audio_track_ref: "beat_b01.wav",
          characters: [
            {
              actor_id: "char_a",
              rig: "stylized_male_a",
              action_clip: "hand_over_object",
              speaks: true,
            },
          ],
        },
      ],
    })!;

    const reviewHtml = renderToStaticMarkup(
      createElement(ReviewWorkbench, {
        initialCandidates: [ep],
        initialBlockingByEpisode: { [ep.episodeId]: blocking },
      }),
    );
    expect(reviewHtml).toContain('data-testid="stage-blocking-table"');
    expect(reviewHtml).toContain("Shot-by-Shot 3D Blocking");
    expect(reviewHtml).toContain("Living Room Warm");
    expect(reviewHtml).toContain("Ots Right");
    expect(reviewHtml).toContain("Hand Over Object");
    expect(reviewHtml).toContain("Lip-Sync On");
    expect(reviewHtml).not.toContain("style=");

    const studioHtml = renderToStaticMarkup(
      createElement(ThemeProvider, {
        children: createElement(ConceptStudio, {
          initialConcepts: snapshot.concepts,
          initialJobs: snapshot.recentJobs,
          allowCloudAi: false,
          inGpuBlackout: false,
        }),
      }),
    );
    expect(studioHtml).toContain("Pick Your Topic");
    expect(studioHtml).not.toContain("style=");
  });
});
