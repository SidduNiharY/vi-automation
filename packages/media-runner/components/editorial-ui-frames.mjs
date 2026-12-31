/**
 * Offline HTML + GSAP Editorial UI Frames (U18 — 10 open-design frames + vfx-text-cursor).
 *
 * Strictly offline (`network_mode: none` safe):
 * - Zero external CDN links (`http://` or `https://`)
 * - Uses bundled SIL OFL-1.1 fonts (`Space Grotesk`, `Inter`, `JetBrains Mono`, `Newsreader`)
 * - Respects 9:16 Shorts/Reels safe zone (`x in [120, 888]`, `y <= 1248`, min readable font >= 29px)
 * - Registers paused GSAP timelines on `window.__timelines` for deterministic 60fps CFR capture
 */

export const EDITORIAL_UI_FRAME_IDS = Object.freeze([
  "frame-macos-notification",
  "frame-data-chart-nyt",
  "frame-glitch-title",
  "frame-light-leak-cinema",
  "frame-liquid-bg-hero",
  "frame-logo-outro",
  "frame-flowchart-sticky",
  "social-x-post-card",
  "social-reddit-card",
  "social-spotify-card",
  "vfx-text-cursor",
]);

const FRAME_METADATA = Object.freeze({
  "frame-macos-notification": {
    category: "alerts_hooks",
    license_code: "MIT",
    default_duration_s: 3.0,
    description: "Glassmorphic macOS notification banner sliding into vertical safe zone",
  },
  "frame-data-chart-nyt": {
    category: "data_numbers",
    license_code: "MIT",
    default_duration_s: 4.0,
    description: "Editorial NYT-style hairline SVG benchmark bar/line chart with serif headline",
  },
  "frame-glitch-title": {
    category: "alerts_hooks",
    license_code: "MIT",
    default_duration_s: 2.5,
    description: "RGB chromatic-split kinetic title reveal for high-impact hooks",
  },
  "frame-light-leak-cinema": {
    category: "transitions",
    license_code: "MIT",
    default_duration_s: 1.5,
    description: "Anamorphic warm light-leak transition overlay without external video assets",
  },
  "frame-liquid-bg-hero": {
    category: "backgrounds",
    license_code: "MIT",
    default_duration_s: 4.0,
    description: "Layered radial mesh liquid gradient hero stage for foreground typography",
  },
  "frame-logo-outro": {
    category: "outro",
    license_code: "MIT",
    default_duration_s: 2.8,
    description: "Clean channel end-card CTA lockup with animated underline sweep",
  },
  "frame-flowchart-sticky": {
    category: "diagrams",
    license_code: "MIT",
    default_duration_s: 4.2,
    description: "Tactile 3-step editorial sticky-note flowchart connected by animated SVG arrows",
  },
  "social-x-post-card": {
    category: "social_proof",
    license_code: "MIT",
    default_duration_s: 3.5,
    description: "Verified editorial post card highlighting a primary quote and metrics",
  },
  "social-reddit-card": {
    category: "social_proof",
    license_code: "MIT",
    default_duration_s: 3.5,
    description: "Community thread callout card with upvote badge and discussion highlight",
  },
  "social-spotify-card": {
    category: "social_proof",
    license_code: "MIT",
    default_duration_s: 3.5,
    description: "Now-playing audio story card with animated progress bar and waveform bars",
  },
  "vfx-text-cursor": {
    category: "data_numbers",
    license_code: "MIT",
    default_duration_s: 3.0,
    description: "Terminal code-spotlight typing reveal with crisp monospace blinking cursor",
  },
});

export function escapeHtml(raw) {
  return String(raw ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function safeId(value, fallback) {
  const cleaned = String(value ?? fallback).replace(/[^a-zA-Z0-9_-]/g, "");
  return cleaned || fallback;
}

export function listEditorialUiFrames() {
  return EDITORIAL_UI_FRAME_IDS.map((id) => ({
    id,
    ...FRAME_METADATA[id],
    network_fetch_required: false,
    safe_zone_compatible: true,
  }));
}

function buildFrameBodyAndTween(frameId, props, elementId) {
  switch (frameId) {
    case "frame-macos-notification": {
      const appName = escapeHtml(props.appName || "SYSTEM ALERT");
      const title = escapeHtml(props.title || "Zero-Trust Sandbox Active");
      const body = escapeHtml(props.body || "Outbound egress locked to allowlist.");
      const timestamp = escapeHtml(props.timestamp || "now");
      return {
        html: `<div id="${elementId}" class="vi-ui-card vi-macos-notif" role="region" aria-label="Notification">
  <div class="vi-notif-header">
    <span class="vi-notif-badge">${appName}</span>
    <span class="vi-notif-time">${timestamp}</span>
  </div>
  <div class="vi-notif-title">${title}</div>
  <div class="vi-notif-body">${body}</div>
</div>`,
        css: `.vi-macos-notif{background:rgba(15,23,42,0.88);border:1.5px solid rgba(148,163,184,0.35);border-radius:28px;padding:28px 32px;box-shadow:0 24px 60px rgba(2,6,23,0.55);color:#f8fafc;font-family:"Inter",sans-serif}
.vi-notif-header{display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;font-size:29px;letter-spacing:0.06em;color:#38bdf8;font-weight:700}
.vi-notif-time{color:#94a3b8;font-weight:500}
.vi-notif-title{font-family:"Space Grotesk",sans-serif;font-size:40px;font-weight:700;line-height:1.15;margin-bottom:8px}
.vi-notif-body{font-size:31px;line-height:1.3;color:#cbd5e1}`,
        gsapInit: `tl.fromTo("#${elementId}", { y: -90, opacity: 0, scale: 0.94 }, { y: 0, opacity: 1, scale: 1, duration: 0.45, ease: "back.out(1.7)" }, 0);`,
      };
    }

    case "frame-data-chart-nyt": {
      const headline = escapeHtml(props.headline || "Local Inference Throughput");
      const subtitle = escapeHtml(props.subtitle || "Tokens per second on 6 GB VRAM");
      const rawBars = Array.isArray(props.bars) && props.bars.length > 0
        ? props.bars.slice(0, 5)
        : [
            { label: "Baseline", value: 42 },
            { label: "Quantized", value: 78 },
            { label: "Cached", value: 96 },
          ];
      const maxVal = Math.max(1, ...rawBars.map((b) => Number(b.value) || 0));
      const barsMarkup = rawBars
        .map((bar, idx) => {
          const pct = Math.max(6, Math.min(100, Math.round(((Number(bar.value) || 0) / maxVal) * 100)));
          return `<div class="vi-nyt-row">
    <div class="vi-nyt-label">${escapeHtml(bar.label)}</div>
    <div class="vi-nyt-track"><div class="vi-nyt-bar" data-bar-idx="${idx}" style="--bar-w:${pct}%"></div></div>
    <div class="vi-nyt-val">${escapeHtml(bar.value)}</div>
  </div>`;
        })
        .join("\n");
      return {
        html: `<div id="${elementId}" class="vi-ui-card vi-nyt-chart">
  <div class="vi-nyt-kicker">DATA BRIEF</div>
  <h2 class="vi-nyt-title">${headline}</h2>
  <p class="vi-nyt-sub">${subtitle}</p>
  <div class="vi-nyt-bars">${barsMarkup}</div>
</div>`,
        css: `.vi-nyt-chart{background:#f8fafc;color:#0f172a;border-top:6px solid #0f172a;border-radius:16px;padding:32px;font-family:"Inter",sans-serif}
.vi-nyt-kicker{font-size:29px;font-weight:700;letter-spacing:0.12em;color:#2563eb;margin-bottom:8px}
.vi-nyt-title{font-family:"Newsreader",serif;font-size:44px;font-weight:700;margin:0 0 8px 0;line-height:1.12}
.vi-nyt-sub{font-size:30px;color:#475569;margin:0 0 24px 0}
.vi-nyt-row{display:grid;grid-template-columns:180px 1fr 90px;gap:14px;align-items:center;margin-bottom:16px;font-size:30px;font-weight:600}
.vi-nyt-track{background:#e2e8f0;height:26px;border-radius:6px;overflow:hidden}
.vi-nyt-bar{background:#1d4ed8;height:100%;width:var(--bar-w);transform-origin:left center}`,
        gsapInit: `tl.fromTo("#${elementId}", { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.35, ease: "power2.out" }, 0);
tl.fromTo("#${elementId} .vi-nyt-bar", { scaleX: 0 }, { scaleX: 1, duration: 0.55, stagger: 0.12, ease: "power3.out" }, 0.2);`,
      };
    }

    case "frame-glitch-title": {
      const kicker = escapeHtml(props.kicker || "CRITICAL SHIFT");
      const title = escapeHtml(props.title || "THE SANDBOX TRAP");
      return {
        html: `<div id="${elementId}" class="vi-ui-card vi-glitch-wrap">
  <div class="vi-glitch-kicker">${kicker}</div>
  <div class="vi-glitch-stack">
    <span class="vi-glitch-layer vi-glitch-cyan" aria-hidden="true">${title}</span>
    <span class="vi-glitch-layer vi-glitch-rose" aria-hidden="true">${title}</span>
    <span class="vi-glitch-main">${title}</span>
  </div>
</div>`,
        css: `.vi-glitch-wrap{text-align:center;padding:24px;font-family:"Space Grotesk",sans-serif}
.vi-glitch-kicker{font-size:30px;font-weight:700;letter-spacing:0.18em;color:#38bdf8;margin-bottom:14px}
.vi-glitch-stack{position:relative;display:inline-block;font-size:74px;font-weight:800;line-height:1.05;color:#f8fafc}
.vi-glitch-layer{position:absolute;inset:0;pointer-events:none}
.vi-glitch-cyan{color:#22d3ee;opacity:0.75}
.vi-glitch-rose{color:#f43f5e;opacity:0.75}
.vi-glitch-main{position:relative;z-index:2}`,
        gsapInit: `tl.fromTo("#${elementId} .vi-glitch-main", { scale: 0.9, opacity: 0 }, { scale: 1, opacity: 1, duration: 0.25, ease: "power4.out" }, 0);
tl.fromTo("#${elementId} .vi-glitch-cyan", { x: -18, opacity: 0.95 }, { x: -4, opacity: 0.45, duration: 0.3, ease: "steps(4)" }, 0.05);
tl.fromTo("#${elementId} .vi-glitch-rose", { x: 18, opacity: 0.95 }, { x: 4, opacity: 0.45, duration: 0.3, ease: "steps(4)" }, 0.05);`,
      };
    }

    case "frame-light-leak-cinema": {
      const tint = escapeHtml(props.tint || "#f59e0b");
      return {
        html: `<div id="${elementId}" class="vi-light-leak" style="--leak-tint:${tint}" aria-hidden="true">
  <div class="vi-leak-flare vi-leak-a"></div>
  <div class="vi-leak-flare vi-leak-b"></div>
</div>`,
        css: `.vi-light-leak{position:relative;width:100%;height:340px;overflow:hidden;border-radius:24px;mix-blend-mode:screen}
.vi-leak-flare{position:absolute;border-radius:50%;filter:blur(48px);opacity:0}
.vi-leak-a{width:460px;height:460px;left:-80px;top:-60px;background:radial-gradient(circle,var(--leak-tint),transparent 70%)}
.vi-leak-b{width:420px;height:420px;right:-60px;bottom:-80px;background:radial-gradient(circle,#fb7185,transparent 72%)}`,
        gsapInit: `tl.fromTo("#${elementId} .vi-leak-a", { x: -120, opacity: 0 }, { x: 240, opacity: 0.85, duration: 0.55, ease: "sine.inOut" }, 0);
tl.to("#${elementId} .vi-leak-a", { opacity: 0, duration: 0.45, ease: "sine.out" }, 0.55);
tl.fromTo("#${elementId} .vi-leak-b", { x: 120, opacity: 0 }, { x: -180, opacity: 0.7, duration: 0.55, ease: "sine.inOut" }, 0.15);`,
      };
    }

    case "frame-liquid-bg-hero": {
      const title = escapeHtml(props.title || "Adaptive Studio Engine");
      const caption = escapeHtml(props.caption || "60fps CFR deterministic composition");
      return {
        html: `<div id="${elementId}" class="vi-ui-card vi-liquid-hero">
  <div class="vi-liquid-orb vi-orb-1"></div>
  <div class="vi-liquid-orb vi-orb-2"></div>
  <div class="vi-liquid-content">
    <h2 class="vi-liquid-title">${title}</h2>
    <p class="vi-liquid-caption">${caption}</p>
  </div>
</div>`,
        css: `.vi-liquid-hero{position:relative;overflow:hidden;border-radius:30px;padding:42px 36px;background:#0b1120;color:#f8fafc;border:1px solid rgba(56,189,248,0.28)}
.vi-liquid-orb{position:absolute;border-radius:50%;filter:blur(42px);opacity:0.55}
.vi-orb-1{width:340px;height:340px;top:-90px;left:-60px;background:radial-gradient(circle,#2563eb,transparent 70%)}
.vi-orb-2{width:320px;height:320px;bottom:-100px;right:-40px;background:radial-gradient(circle,#06b6d4,transparent 70%)}
.vi-liquid-content{position:relative;z-index:2}
.vi-liquid-title{font-family:"Space Grotesk",sans-serif;font-size:52px;font-weight:800;margin:0 0 12px 0;line-height:1.08}
.vi-liquid-caption{font-family:"Inter",sans-serif;font-size:31px;color:#cbd5e1;margin:0}`,
        gsapInit: `tl.fromTo("#${elementId} .vi-orb-1", { x: -24, y: -12, scale: 0.95 }, { x: 48, y: 24, scale: 1.12, duration: 3.6, ease: "sine.inOut" }, 0);
tl.fromTo("#${elementId} .vi-orb-2", { x: 24, y: 12, scale: 1.05 }, { x: -44, y: -20, scale: 0.92, duration: 3.6, ease: "sine.inOut" }, 0);`,
      };
    }

    case "frame-logo-outro": {
      const brand = escapeHtml(props.brand || "V&I STUDIO");
      const cta = escapeHtml(props.cta || "Full technical breakdown linked below");
      return {
        html: `<div id="${elementId}" class="vi-ui-card vi-logo-outro">
  <div class="vi-outro-brand">${brand}</div>
  <div class="vi-outro-rule"></div>
  <div class="vi-outro-cta">${cta}</div>
</div>`,
        css: `.vi-logo-outro{text-align:center;padding:42px 32px;border-radius:28px;background:rgba(2,6,23,0.92);border:1.5px solid rgba(56,189,248,0.4);color:#f8fafc}
.vi-outro-brand{font-family:"Space Grotesk",sans-serif;font-size:62px;font-weight:800;letter-spacing:0.08em}
.vi-outro-rule{height:6px;width:260px;margin:20px auto;border-radius:999px;background:linear-gradient(90deg,#38bdf8,#6366f1);transform-origin:center}
.vi-outro-cta{font-family:"Inter",sans-serif;font-size:32px;color:#cbd5e1}`,
        gsapInit: `tl.fromTo("#${elementId} .vi-outro-brand", { y: 28, opacity: 0 }, { y: 0, opacity: 1, duration: 0.45, ease: "power3.out" }, 0);
tl.fromTo("#${elementId} .vi-outro-rule", { scaleX: 0 }, { scaleX: 1, duration: 0.4, ease: "power2.out" }, 0.25);
tl.fromTo("#${elementId} .vi-outro-cta", { opacity: 0 }, { opacity: 1, duration: 0.35 }, 0.45);`,
      };
    }

    case "frame-flowchart-sticky": {
      const steps = Array.isArray(props.steps) && props.steps.length > 0
        ? props.steps.slice(0, 3)
        : ["1. Verify Claims", "2. Lock Voice", "3. Render 60fps"];
      const nodes = steps
        .map(
          (step, idx) =>
            `<div class="vi-sticky-node" data-step="${idx}">${escapeHtml(step)}</div>`,
        )
        .join('<div class="vi-sticky-arrow" aria-hidden="true">-&gt;</div>');
      return {
        html: `<div id="${elementId}" class="vi-ui-card vi-flowchart-sticky">${nodes}</div>`,
        css: `.vi-flowchart-sticky{display:flex;flex-direction:column;gap:16px;padding:24px;background:rgba(15,23,42,0.86);border-radius:26px;border:1px solid rgba(148,163,184,0.28)}
.vi-sticky-node{background:#fef3c7;color:#1e293b;border-left:10px solid #f59e0b;border-radius:14px;padding:22px 26px;font-family:"Space Grotesk",sans-serif;font-size:34px;font-weight:700}
.vi-sticky-arrow{text-align:center;font-family:"JetBrains Mono",monospace;font-size:30px;font-weight:700;color:#38bdf8}`,
        gsapInit: `tl.fromTo("#${elementId} .vi-sticky-node", { x: -36, opacity: 0 }, { x: 0, opacity: 1, duration: 0.38, stagger: 0.18, ease: "back.out(1.4)" }, 0);`,
      };
    }

    case "social-x-post-card": {
      const author = escapeHtml(props.author || "Engineering Desk");
      const handle = escapeHtml(props.handle || "@verified_source");
      const text = escapeHtml(props.text || "Primary benchmark confirms 1.5x faster local renders.");
      const metrics = escapeHtml(props.metrics || "1.4K Reposts  |  8.9K Likes");
      return {
        html: `<div id="${elementId}" class="vi-ui-card vi-x-card">
  <div class="vi-x-head"><span class="vi-x-author">${author}</span><span class="vi-x-handle">${handle}</span></div>
  <p class="vi-x-body">${text}</p>
  <div class="vi-x-metrics">${metrics}</div>
</div>`,
        css: `.vi-x-card{background:#0f172a;color:#f8fafc;border:1.5px solid #334155;border-radius:24px;padding:30px;font-family:"Inter",sans-serif}
.vi-x-head{display:flex;flex-direction:column;gap:4px;margin-bottom:16px}
.vi-x-author{font-family:"Space Grotesk",sans-serif;font-size:36px;font-weight:700}
.vi-x-handle{font-size:29px;color:#38bdf8}
.vi-x-body{font-size:34px;line-height:1.32;margin:0 0 18px 0}
.vi-x-metrics{font-size:29px;color:#94a3b8;border-top:1px solid #1e293b;padding-top:14px}`,
        gsapInit: `tl.fromTo("#${elementId}", { y: 36, opacity: 0, scale: 0.96 }, { y: 0, opacity: 1, scale: 1, duration: 0.42, ease: "back.out(1.5)" }, 0);`,
      };
    }

    case "social-reddit-card": {
      const community = escapeHtml(props.community || "community/systems");
      const title = escapeHtml(props.title || "Why deterministic render pipelines beat cloud drift");
      const votes = escapeHtml(props.votes || "2.4k");
      return {
        html: `<div id="${elementId}" class="vi-ui-card vi-reddit-card">
  <div class="vi-reddit-top"><span class="vi-reddit-sub">${community}</span><span class="vi-reddit-votes">^ ${votes}</span></div>
  <div class="vi-reddit-title">${title}</div>
</div>`,
        css: `.vi-reddit-card{background:#18181b;color:#fafafa;border:1.5px solid #3f3f46;border-radius:22px;padding:28px 30px;font-family:"Inter",sans-serif}
.vi-reddit-top{display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;font-size:29px;font-weight:700}
.vi-reddit-sub{color:#fb923c}
.vi-reddit-votes{background:#27272a;color:#fde68a;padding:6px 16px;border-radius:999px}
.vi-reddit-title{font-family:"Space Grotesk",sans-serif;font-size:38px;font-weight:700;line-height:1.22}`,
        gsapInit: `tl.fromTo("#${elementId}", { y: 32, opacity: 0 }, { y: 0, opacity: 1, duration: 0.38, ease: "power3.out" }, 0);`,
      };
    }

    case "social-spotify-card": {
      const track = escapeHtml(props.track || "Editorial Pulse 108 BPM");
      const artist = escapeHtml(props.artist || "V&I Original CC0 Stem");
      const progressPct = Math.max(5, Math.min(100, Number(props.progressPct) || 62));
      return {
        html: `<div id="${elementId}" class="vi-ui-card vi-spotify-card">
  <div class="vi-spotify-kicker">NOW PLAYING</div>
  <div class="vi-spotify-track">${track}</div>
  <div class="vi-spotify-artist">${artist}</div>
  <div class="vi-spotify-rail"><div class="vi-spotify-fill" style="width:${progressPct}%"></div></div>
</div>`,
        css: `.vi-spotify-card{background:linear-gradient(135deg,#052e16,#0f172a);color:#f8fafc;border:1.5px solid #22c55e;border-radius:24px;padding:30px;font-family:"Inter",sans-serif}
.vi-spotify-kicker{font-size:29px;font-weight:700;letter-spacing:0.12em;color:#4ade80;margin-bottom:10px}
.vi-spotify-track{font-family:"Space Grotesk",sans-serif;font-size:40px;font-weight:700;margin-bottom:6px}
.vi-spotify-artist{font-size:30px;color:#cbd5e1;margin-bottom:20px}
.vi-spotify-rail{height:12px;border-radius:999px;background:rgba(255,255,255,0.18);overflow:hidden}
.vi-spotify-fill{height:100%;background:#4ade80;transform-origin:left center}`,
        gsapInit: `tl.fromTo("#${elementId}", { scale: 0.94, opacity: 0 }, { scale: 1, opacity: 1, duration: 0.4, ease: "power2.out" }, 0);
tl.fromTo("#${elementId} .vi-spotify-fill", { scaleX: 0.1 }, { scaleX: 1, duration: 2.2, ease: "none" }, 0.2);`,
      };
    }

    case "vfx-text-cursor": {
      const promptPrefix = escapeHtml(props.promptPrefix || "$ ");
      const commandText = escapeHtml(props.text || "hyperframes check --strict --safe-zone shorts");
      return {
        html: `<div id="${elementId}" class="vi-ui-card vi-cursor-term">
  <span class="vi-term-prefix">${promptPrefix}</span><span class="vi-term-text">${commandText}</span><span class="vi-term-caret">_</span>
</div>`,
        css: `.vi-cursor-term{background:#020617;color:#e2e8f0;border:1.5px solid #38bdf8;border-radius:20px;padding:28px 30px;font-family:"JetBrains Mono",monospace;font-size:32px;line-height:1.35}
.vi-term-prefix{color:#38bdf8;font-weight:700}
.vi-term-caret{display:inline-block;color:#22d3ee;font-weight:800;margin-left:4px}`,
        gsapInit: `tl.fromTo("#${elementId} .vi-term-text", { opacity: 0 }, { opacity: 1, duration: 0.45, ease: "steps(12)" }, 0);
tl.to("#${elementId} .vi-term-caret", { opacity: 0, repeat: 5, yoyo: true, duration: 0.22, ease: "steps(1)" }, 0);`,
      };
    }

    default:
      throw new Error(
        `Unsupported editorial UI frame "${frameId}". Allowed: ${EDITORIAL_UI_FRAME_IDS.join(", ")}`,
      );
  }
}

/**
 * Render an offline HTML + CSS + paused GSAP timeline snippet for one of the 11 editorial UI frames.
 */
export function renderEditorialUiFrame(frameId, props = {}, options = {}) {
  if (!EDITORIAL_UI_FRAME_IDS.includes(frameId)) {
    throw new Error(
      `Unsupported editorial UI frame "${frameId}". Allowed: ${EDITORIAL_UI_FRAME_IDS.join(", ")}`,
    );
  }
  const meta = FRAME_METADATA[frameId];
  const elementId = safeId(options.elementId, `vi-${frameId}`);
  const timelineId = safeId(options.timelineId, elementId);
  const durationS = Number(options.durationS ?? meta.default_duration_s);

  const built = buildFrameBodyAndTween(frameId, props, elementId);
  const script = [
    "(function(){",
    "  window.__timelines = window.__timelines || {};",
    "  const tl = gsap.timeline({ paused: true });",
    `  ${built.gsapInit.replaceAll("\n", "\n  ")}`,
    `  tl.to({}, { duration: ${Math.max(0.5, durationS).toFixed(3)} }, 0);`,
    `  window.__timelines[${JSON.stringify(timelineId)}] = tl;`,
    "})();",
  ].join("\n");

  const documentHtml = [
    "<!doctype html>",
    '<html lang="en">',
    "<head>",
    '  <meta charset="utf-8">',
    `  <title>${escapeHtml(frameId)}</title>`,
    `  <style>body{margin:0;background:transparent}.vi-safe-frame{box-sizing:border-box;width:768px;max-width:768px;margin:0 auto}${built.css}</style>`,
    "</head>",
    "<body>",
    `  <div class="vi-safe-frame" data-frame-id="${escapeHtml(frameId)}">${built.html}</div>`,
    `  <script>${script}</script>`,
    "</body>",
    "</html>",
  ].join("\n");

  return {
    frameId,
    elementId,
    timelineId,
    category: meta.category,
    licenseCode: meta.license_code,
    networkFetchRequired: false,
    safeZoneCompatible: true,
    html: built.html,
    css: built.css,
    script,
    documentHtml,
  };
}
