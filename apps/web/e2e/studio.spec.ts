import { expect, test, type Page } from "@playwright/test";

const STUDIO_ROUTES = [
  "/",
  "/create",
  "/review",
  "/analytics",
  "/settings",
  "/profiles",
  "/security",
] as const;

const EXTRA_HEADERS: Record<string, string> = process.env.VI_E2E_OWNER_HEADER
  ? { "tailscale-user-login": process.env.VI_E2E_OWNER_HEADER }
  : {};

async function attachErrorCollectors(page: Page) {
  const consoleErrors: string[] = [];
  const pageErrors: string[] = [];
  const failedResponses: string[] = [];

  page.on("console", (msg) => {
    if (msg.type() === "error") {
      consoleErrors.push(msg.text());
    }
  });
  page.on("pageerror", (err) => {
    pageErrors.push(err.message);
  });
  page.on("response", (res) => {
    if (res.status() >= 400) {
      failedResponses.push(`${res.status()} ${res.request().method()} ${res.url()}`);
    }
  });

  return { consoleErrors, pageErrors, failedResponses };
}

test.describe("V&I Creator Studio Live E2E Verification Suite (U31)", () => {
  test.use({
    extraHTTPHeaders: EXTRA_HEADERS,
  });

  test("all studio routes render HTTP 200 with zero console/network errors and zero horizontal overflow", async ({
    page,
  }) => {
    const { consoleErrors, pageErrors, failedResponses } =
      await attachErrorCollectors(page);

    for (const route of STUDIO_ROUTES) {
      const response = await page.goto(route, { waitUntil: "networkidle" });
      expect(response?.status(), `Expected HTTP 200 on ${route}`).toBe(200);

      const overflow = await page.evaluate(() => ({
        scrollWidth: document.documentElement.scrollWidth,
        innerWidth: window.innerWidth,
      }));
      expect(
        overflow.scrollWidth,
        `Horizontal overflow detected on ${route}: ${overflow.scrollWidth} > ${overflow.innerWidth}`,
      ).toBeLessThanOrEqual(overflow.innerWidth + 1);
    }

    expect(consoleErrors, "Console errors detected").toEqual([]);
    expect(pageErrors, "Uncaught page errors detected").toEqual([]);
    expect(failedResponses, "Failed >=400 HTTP requests detected").toEqual([]);
  });

  test("switches cleanly between Dark and Light themes and persists across reload with zero CSP errors", async ({
    page,
  }) => {
    const { consoleErrors, pageErrors } = await attachErrorCollectors(page);

    await page.goto("/", { waitUntil: "networkidle" });

    const initialTheme = await page.evaluate(
      () => document.documentElement.dataset.theme,
    );
    expect(initialTheme).toBe("dark");

    const isMobile = (page.viewportSize()?.width ?? 1440) < 768;
    const toggle = page.getByTestId(
      isMobile ? "theme-toggle-mobile" : "theme-toggle-desktop",
    );
    await expect(toggle).toBeVisible();

    const darkBgToken = await page.evaluate(() =>
      getComputedStyle(document.documentElement)
        .getPropertyValue("--studio-bg")
        .trim(),
    );
    expect(darkBgToken).toBe("14 16 20");

    await toggle.click();
    await expect
      .poll(async () =>
        page.evaluate(() => document.documentElement.dataset.theme),
      )
      .toBe("light");

    // Wait 1 animation frame so CSS custom properties settle cleanly
    await page.evaluate(
      () => new Promise<void>((resolve) => requestAnimationFrame(() => resolve())),
    );
    const lightBgToken = await page.evaluate(() =>
      getComputedStyle(document.documentElement)
        .getPropertyValue("--studio-bg")
        .trim(),
    );
    expect(lightBgToken).toBe("247 247 245");
    expect(lightBgToken).not.toBe(darkBgToken);

    await page.reload({ waitUntil: "networkidle" });
    const persistedTheme = await page.evaluate(
      () => document.documentElement.dataset.theme,
    );
    expect(persistedTheme).toBe("light");
    const persistedBgToken = await page.evaluate(() =>
      getComputedStyle(document.documentElement)
        .getPropertyValue("--studio-bg")
        .trim(),
    );
    expect(persistedBgToken).toBe("247 247 245");

    // Toggle back to dark to leave clean default state
    await toggle.click();
    await expect
      .poll(async () =>
        page.evaluate(() => document.documentElement.dataset.theme),
      )
      .toBe("dark");
    await page.evaluate(
      () => new Promise<void>((resolve) => requestAnimationFrame(() => resolve())),
    );
    const restoredBgToken = await page.evaluate(() =>
      getComputedStyle(document.documentElement)
        .getPropertyValue("--studio-bg")
        .trim(),
    );
    expect(restoredBgToken).toBe("14 16 20");

    expect(consoleErrors).toEqual([]);
    expect(pageErrors).toEqual([]);
  });

  test("walks through the guided 4-step Create Wizard cleanly one step at a time", async ({
    page,
  }) => {
    const { consoleErrors, pageErrors } = await attachErrorCollectors(page);

    await page.goto("/create", { waitUntil: "networkidle" });

    // Step 1 visible, Step 2 hidden
    await expect(page.getByTestId("wizard-step-1")).toBeVisible();
    await expect(page.getByTestId("wizard-step-2")).toHaveCount(0);

    const topicInput = page.getByTestId("topic-input");
    await topicInput.fill("How a 6 GB Laptop Renders 60fps AI Videos Locally");
    await page.getByTestId("wizard-btn-next").click();

    // Step 2: Featured 3D Explainer / Character Story cards + Stage 3D Presets + 3D Scene Pack
    await expect(page.getByTestId("wizard-step-2")).toBeVisible();
    await expect(page.getByTestId("studio-style-explainer_3d")).toBeVisible();
    await expect(
      page.getByTestId("studio-style-character_story_3d"),
    ).toBeVisible();
    await page.getByTestId("studio-style-explainer_3d").click();
    await expect(page.getByTestId("cast-preset-selector")).toBeVisible();
    await expect(page.getByTestId("starting-set-selector")).toBeVisible();
    await expect(page.getByTestId("caption-style-selector")).toBeVisible();
    await expect(page.getByTestId("diegetic-brand-input")).toBeVisible();
    await page.getByTestId("diegetic-brand-input").fill("V&I");

    await expect(page.getByTestId("studio-style-zack_3d")).toBeVisible();
    await page.getByTestId("studio-style-zack_3d").click();
    await expect(page.getByTestId("studio-style-zack_3d")).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await expect(page.getByTestId("genre-pack-selector")).toBeVisible();
    await page.getByTestId("genre-pack-mechanical-engineering").click();
    await expect(
      page.getByTestId("genre-pack-mechanical-engineering"),
    ).toHaveAttribute("aria-pressed", "true");
    await page.getByTestId("format-card-short_9x16").click();
    await expect(
      page.getByTestId("production-mode-preview_first"),
    ).toBeVisible();
    await page.getByTestId("production-mode-preview_first").click();
    await expect(
      page.getByTestId("production-mode-preview_first"),
    ).toHaveAttribute("aria-pressed", "true");
    await page.getByTestId("voice-card-multi_speaker_cast").click();
    await page.getByTestId("wizard-btn-next").click();

    // Step 3: Pick Opening Hook & optional Edit Script disclosure
    await expect(page.getByTestId("wizard-step-3")).toBeVisible();
    await page.getByTestId("btn-generate-hooks").click();
    await expect(page.getByTestId("hook-candidate-1")).toBeVisible();
    await page.getByTestId("hook-candidate-1").click();

    const editScript = page.getByTestId("edit-script-disclosure");
    await expect(editScript).not.toHaveAttribute("open", "");
    await editScript.locator("summary").click();
    await expect(editScript).toHaveAttribute("open", "");

    await page.getByTestId("wizard-btn-next").click();

    // Step 4: Create Video ready
    await expect(page.getByTestId("wizard-step-4")).toBeVisible();
    await expect(page.getByTestId("btn-launch-generation")).toBeVisible();

    expect(consoleErrors).toEqual([]);
    expect(pageErrors).toEqual([]);
  });

  test("renders /review cleanly with either a friendly empty state or healthy 206 HTML5 video playback", async ({
    page,
  }) => {
    const { consoleErrors, pageErrors, failedResponses } =
      await attachErrorCollectors(page);

    const mediaResponses: number[] = [];
    page.on("response", (res) => {
      if (res.url().includes("/api/media/")) {
        mediaResponses.push(res.status());
      }
    });

    await page.goto("/review", { waitUntil: "networkidle" });

    const emptyState = page.getByTestId("review-empty-state");
    const videoPlayer = page.getByTestId("html5-video-player");

    if (await emptyState.isVisible()) {
      await expect(page.getByTestId("review-empty-create-btn")).toBeVisible();
    } else if (await videoPlayer.isVisible()) {
      await expect
        .poll(
          async () =>
            videoPlayer.evaluate((el) => {
              const vid = el as HTMLVideoElement;
              return {
                readyState: vid.readyState,
                errorCode: vid.error?.code ?? null,
              };
            }),
          { timeout: 15_000 },
        )
        .toEqual(
          expect.objectContaining({
            errorCode: null,
          }),
        );

      // Verify media requests succeeded (200 or 206 Partial Content)
      for (const status of mediaResponses) {
        expect([200, 206]).toContain(status);
      }

      // Toggle Phone Safe-Zone & inspect Security Details drawer
      const safeZoneBtn = page.getByTestId("btn-toggle-safe-zone");
      if (await safeZoneBtn.isVisible()) {
        await safeZoneBtn.click();
        await expect(page.getByTestId("vertical-safe-zone-guide")).toBeVisible();
      }
      const secDrawer = page.getByTestId("security-details-drawer");
      await expect(secDrawer).toBeVisible();
      await secDrawer.locator("summary").click();
      await expect(page.getByTestId("artifact-sha256")).toBeVisible();

      // Open Pure-SVG Story Flow & 3D Beat Map drawer
      const diagramDrawer = page.getByTestId("story-flow-diagram-drawer");
      await expect(diagramDrawer).toBeVisible();
      await diagramDrawer.locator("summary").click();
      await expect(page.getByTestId("diagram-view")).toBeVisible();
    } else {
      await expect(page.getByTestId("video-preview-unavailable")).toBeVisible();
    }

    expect(consoleErrors).toEqual([]);
    expect(pageErrors).toEqual([]);
    expect(failedResponses).toEqual([]);
  });

  test("opens and closes Cmd+K Command Palette cleanly via keyboard with zero console errors", async ({
    page,
  }) => {
    const { consoleErrors, pageErrors } = await attachErrorCollectors(page);

    await page.goto("/", { waitUntil: "networkidle" });

    // Open with keyboard shortcut (Control+k works cross-platform in Chromium)
    await page.keyboard.press("Control+k");
    await expect(page.getByTestId("cmdk-dialog")).toBeVisible();

    const input = page.getByTestId("cmdk-input");
    await input.fill("Create");
    await expect(page.getByTestId("cmdk-item-nav-create")).toBeVisible();

    // Close with Escape
    await page.keyboard.press("Escape");
    await expect(page.getByTestId("cmdk-dialog")).toHaveCount(0);

    expect(consoleErrors).toEqual([]);
    expect(pageErrors).toEqual([]);
  });

  test("displays Performance AI self-improvement progress and Settings 4 sub-tabs with live models", async ({
    page,
  }) => {
    const { consoleErrors, pageErrors, failedResponses } =
      await attachErrorCollectors(page);

    await page.goto("/analytics", { waitUntil: "networkidle" });
    await expect(page.getByTestId("rl-status-strip")).toBeVisible();
    await expect(page.getByTestId("rl-gepa-progress")).toBeVisible();
    await expect(page.getByTestId("rl-orpo-progress")).toBeVisible();
    await expect(page.getByTestId("studio-ab-winner-form")).toBeVisible();

    const rlDrawer = page.getByTestId("technical-rl-drawer");
    await rlDrawer.locator("summary").click();
    await expect(rlDrawer).toHaveAttribute("open", "");

    // Settings 4 sub-tabs
    await page.goto("/settings", { waitUntil: "networkidle" });
    await expect(page.getByTestId("settings-panel-channels")).toBeVisible();

    await page.getByTestId("settings-tab-models").click();
    await expect(page.getByTestId("settings-panel-models")).toBeVisible();
    await expect(page.getByTestId("cloud-ai-gate-badge")).toBeVisible();

    await page.getByTestId("settings-tab-gpu").click();
    await expect(page.getByTestId("settings-panel-gpu")).toBeVisible();

    await page.getByTestId("settings-tab-security").click();
    await expect(page.getByTestId("settings-panel-security")).toBeVisible();
    const secDetails = page.getByTestId("security-technical-details");
    await secDetails.locator("summary").click();
    await expect(secDetails).toHaveAttribute("open", "");

    expect(consoleErrors).toEqual([]);
    expect(pageErrors).toEqual([]);
    expect(failedResponses).toEqual([]);
  });
});
