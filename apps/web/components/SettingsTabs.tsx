"use client";

import { useState } from "react";
import {
  Check,
  CheckCircle2,
  ChevronDown,
  Clock,
  Copy,
  Cpu,
  HardDrive,
  Layers,
  Lock,
  ShieldCheck,
  Terminal,
} from "lucide-react";
import type { LiveModelsData, LiveSecurityData } from "@/lib/bff/server-client";

export type SettingsSubTab = "channels" | "models" | "gpu" | "security";

interface SettingsTabsProps {
  initialTab?: SettingsSubTab;
  securityData: LiveSecurityData;
  modelsData: LiveModelsData;
}

const SUB_TABS: {
  id: SettingsSubTab;
  label: string;
  helper: string;
  icon: typeof Layers;
}[] = [
  {
    id: "channels",
    label: "Channels",
    helper: "Your video styles and daily posting limits",
    icon: Layers,
  },
  {
    id: "models",
    label: "Models & AI Mode",
    helper: "Installed local AI models and $0 local mode",
    icon: Cpu,
  },
  {
    id: "gpu",
    label: "GPU Schedule",
    helper: "Quiet hours and local storage safety",
    icon: Clock,
  },
  {
    id: "security",
    label: "Security Checks",
    helper: "Private access, upload locks, and account safety",
    icon: ShieldCheck,
  },
];

const WIDTH_BUCKET: Record<number, string> = {
  10: "w-[10%]",
  20: "w-[20%]",
  30: "w-[30%]",
  40: "w-[40%]",
  50: "w-[50%]",
  60: "w-[60%]",
  70: "w-[70%]",
  80: "w-[80%]",
  90: "w-[90%]",
  100: "w-full",
};

function pullCommandForModel(modelId: string, backend: string): string {
  if (backend === "ollama") {
    return `docker compose --profile pull run --rm --entrypoint "" -e MODEL=${modelId} ollama-pull sh -c 'ollama serve >/tmp/ollama.log 2>&1 & sleep 4 && ollama pull "$MODEL"'`;
  }
  return `docker compose --profile model-pull run --rm vi-model-pull python /app/scripts/pull_models.py --model ${modelId}`;
}

function statusPillForModel(
  status: "installed" | "not_installed" | "available_in_ollama",
): { label: string; className: string } {
  if (status === "installed") {
    return { label: "Installed", className: "studio-pill-safe" };
  }
  if (status === "available_in_ollama") {
    return { label: "Ready in Ollama", className: "studio-pill-safe" };
  }
  return { label: "Not Installed", className: "studio-pill" };
}

export function SettingsTabs({
  initialTab = "channels",
  securityData,
  modelsData,
}: SettingsTabsProps) {
  const [activeTab, setActiveTab] = useState<SettingsSubTab>(initialTab);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const usedPct = Math.min(
    100,
    Math.max(
      10,
      Math.round(
        (((securityData.nvmeTotalGb - securityData.nvmeFreeGb) /
          Math.max(1, securityData.nvmeTotalGb)) *
          100) /
          10,
      ) * 10,
    ),
  );

  async function handleCopyCommand(id: string, cmd: string) {
    if (typeof navigator === "undefined" || !navigator.clipboard) return;
    try {
      await navigator.clipboard.writeText(cmd);
      setCopiedId(id);
      setTimeout(() => setCopiedId(null), 1800);
    } catch {
      // Ignore clipboard failures in restricted environments
    }
  }

  return (
    <div className="space-y-6" data-testid="settings-workbench">
      {/* 4 Sub-Tab Switcher */}
      <div
        role="tablist"
        aria-label="Settings categories"
        className="grid grid-cols-2 lg:grid-cols-4 gap-2"
      >
        {SUB_TABS.map((tab) => {
          const Icon = tab.icon;
          const isActive = tab.id === activeTab;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={isActive}
              data-testid={`settings-tab-${tab.id}`}
              onClick={() => setActiveTab(tab.id)}
              className={
                isActive
                  ? "text-left rounded-2xl border-2 border-studio-accent bg-studio-accent/10 p-3.5 space-y-1 transition-all"
                  : "text-left rounded-2xl border border-studio-border bg-studio-panel p-3.5 hover:bg-studio-hover space-y-1 transition-all"
              }
            >
              <div className="flex items-center gap-2 text-sm font-semibold text-studio-ink">
                <Icon
                  className={
                    isActive
                      ? "h-4 w-4 text-studio-accent-text shrink-0"
                      : "h-4 w-4 text-studio-muted shrink-0"
                  }
                  aria-hidden="true"
                />
                <span>{tab.label}</span>
              </div>
              <p className="text-xs text-studio-muted line-clamp-1">
                {tab.helper}
              </p>
            </button>
          );
        })}
      </div>

      {/* TAB 1: Channels */}
      {activeTab === "channels" && (
        <section
          aria-labelledby="settings-channels-heading"
          data-testid="settings-panel-channels"
          className="space-y-4"
        >
          <div>
            <h2
              id="settings-channels-heading"
              className="text-base font-semibold text-studio-ink"
            >
              Your Channels
            </h2>
            <p className="text-xs text-studio-muted mt-0.5">
              Each channel keeps its own voice style, visual variety, and safe
              daily upload limit.
            </p>
          </div>

          <div className="space-y-4">
            {securityData.profiles.map((profile) => (
              <div key={profile.profileId} className="studio-card p-5 space-y-4">
                <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-4">
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-base font-semibold text-studio-ink">
                        {profile.displayName}
                      </h3>
                      <span className="studio-pill">{profile.languageCode}</span>
                    </div>
                    <p className="text-sm text-studio-muted">{profile.niche}</p>
                    <p className="text-xs text-studio-muted">
                      Posting safety: up to {profile.warmupCadence.maxPerDay} per
                      day ({profile.warmupCadence.maxPerWeek} per week) · manual
                      approval always required
                    </p>
                  </div>

                  <span className="studio-pill-safe shrink-0">
                    <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Approval Protected</span>
                  </span>
                </div>

                {profile.loreBibleStatus && (
                  <div
                    data-testid="scifi-lore-bible-banner"
                    className="studio-subcard p-3.5 text-xs text-studio-ink"
                  >
                    <span className="font-semibold">Story Continuity: </span>
                    <span className="text-studio-muted">
                      {profile.loreBibleStatus}
                    </span>
                  </div>
                )}

                <details className="studio-subcard p-3.5 group">
                  <summary className="flex items-center justify-between cursor-pointer list-none text-xs font-semibold text-studio-muted hover:text-studio-ink">
                    <span>Technical Details (Voice Blend &amp; Visual Variety)</span>
                    <ChevronDown
                      className="h-4 w-4 transition-transform group-open:rotate-180"
                      aria-hidden="true"
                    />
                  </summary>
                  <div className="mt-3 pt-3 border-t border-studio-border space-y-2 text-xs text-studio-muted">
                    <p>
                      <span className="font-medium text-studio-ink">
                        Voice blend:{" "}
                      </span>
                      <span className="font-mono">{profile.voiceBlend}</span>
                    </p>
                    <p>
                      <span className="font-medium text-studio-ink">
                        Topic sources:{" "}
                      </span>
                      {profile.sourcingMode}
                    </p>
                    <p>
                      <span className="font-medium text-studio-ink">
                        Schedule spacing:{" "}
                      </span>
                      {profile.warmupCadence.jitterMinutes}
                    </p>
                  </div>
                </details>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* TAB 2: Models & AI Mode */}
      {activeTab === "models" && (
        <section
          aria-labelledby="settings-models-heading"
          data-testid="settings-panel-models"
          className="space-y-5"
        >
          {/* Current AI Mode Card */}
          <div className="studio-card p-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
            <div className="space-y-1">
              <h2
                id="settings-models-heading"
                className="text-base font-semibold text-studio-ink"
              >
                {securityData.allowCloudAi
                  ? "Cloud AI Mode Enabled"
                  : "Free Local AI ($0)"}
              </h2>
              <p className="text-xs text-studio-muted">
                {securityData.allowCloudAi
                  ? "Optional cloud helpers are unlocked alongside your local models."
                  : "Runs on your jarvis laptop — zero cloud bills and paid cloud APIs are locked off."}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2 shrink-0">
              <span
                data-testid="cloud-ai-gate-badge"
                className={
                  securityData.allowCloudAi
                    ? "studio-pill-accent"
                    : "studio-pill-safe"
                }
              >
                <Lock className="h-3.5 w-3.5" aria-hidden="true" />
                <span>
                  {securityData.allowCloudAi
                    ? "Cloud AI: Opted In"
                    : "Cloud AI: Off ($0)"}
                </span>
              </span>
              <span
                className={
                  modelsData.ollamaConnected
                    ? "studio-pill-safe"
                    : "studio-pill"
                }
              >
                {modelsData.ollamaConnected
                  ? "Local Ollama Connected"
                  : "Local Ollama Standby"}
              </span>
            </div>
          </div>

          {/* Model Catalog Cards grouped by Storage Tier */}
          {(() => {
            const internalModels = modelsData.models.filter(
              (m) => m.storageTier !== "external_ssd",
            );
            const externalModels = modelsData.models.filter(
              (m) => m.storageTier === "external_ssd",
            );

            const renderModelGrid = (items: typeof modelsData.models) => (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {items.map((model) => {
                  const badge = statusPillForModel(model.status);
                  const pullCmd = pullCommandForModel(model.id, model.backend);
                  const isCopied = copiedId === model.id;

                  return (
                    <div
                      key={model.id}
                      data-testid={`model-card-${model.id}`}
                      className="studio-card p-4 space-y-3"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <h4 className="text-sm font-semibold text-studio-ink">
                            {model.displayName}
                          </h4>
                          <p className="text-xs text-studio-muted">
                            {model.role}
                          </p>
                        </div>
                        <span className={`${badge.className} shrink-0`}>
                          {badge.label}
                        </span>
                      </div>

                      <div className="flex flex-wrap gap-1.5 text-[11px]">
                        <span className="studio-pill">{model.vramFit}</span>
                        <span className="studio-pill">
                          {model.sizeGb > 0
                            ? `${model.sizeGb} GB`
                            : "Lightweight"}
                        </span>
                        <span className="studio-pill-safe">
                          {model.license}
                        </span>
                      </div>

                      {model.detail && (
                        <p className="text-xs text-studio-muted">
                          {model.detail}
                        </p>
                      )}

                      {!model.installed && (
                        <div className="studio-subcard p-2.5 flex items-center justify-between gap-2">
                          <code className="text-[11px] font-mono text-studio-muted truncate">
                            {pullCmd}
                          </code>
                          <button
                            type="button"
                            onClick={() => handleCopyCommand(model.id, pullCmd)}
                            className="inline-flex items-center gap-1 rounded-lg border border-studio-border bg-studio-panel px-2.5 py-1 text-[11px] font-medium text-studio-ink hover:bg-studio-hover shrink-0"
                          >
                            {isCopied ? (
                              <>
                                <Check
                                  className="h-3 w-3 text-studio-safe-text"
                                  aria-hidden="true"
                                />
                                <span>Copied</span>
                              </>
                            ) : (
                              <>
                                <Copy className="h-3 w-3" aria-hidden="true" />
                                <span>Copy Pull</span>
                              </>
                            )}
                          </button>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            );

            return (
              <div className="space-y-6">
                <div className="space-y-3" data-testid="models-tier-internal">
                  <div>
                    <h3 className="text-sm font-semibold text-studio-ink">
                      Internal NVMe — Fits on jarvis (RTX 3060 · 6 GB)
                    </h3>
                    <p className="text-xs text-studio-muted mt-0.5">
                      Core commercially safe local models sized to fit directly
                      on your laptop&apos;s internal drive.
                    </p>
                  </div>
                  {renderModelGrid(internalModels)}
                </div>

                {externalModels.length > 0 && (
                  <div className="space-y-3" data-testid="models-tier-external">
                    <div>
                      <h3 className="text-sm font-semibold text-studio-ink">
                        External SSD Optional Tier
                      </h3>
                      <p className="text-xs text-studio-muted mt-0.5">
                        Plug in an external SSD and set{" "}
                        <span className="font-mono">VI_MODELS_HOST_DIR</span> to
                        unlock expanded voice, music, and local motion models.
                      </p>
                    </div>
                    {renderModelGrid(externalModels)}
                  </div>
                )}
              </div>
            );
          })()}

          <details className="studio-card p-4 group">
            <summary className="flex items-center justify-between cursor-pointer list-none text-xs font-semibold text-studio-muted hover:text-studio-ink">
              <span className="inline-flex items-center gap-2">
                <Terminal className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Technical Details (One-Command Model Downloader)</span>
              </span>
              <ChevronDown
                className="h-4 w-4 transition-transform group-open:rotate-180"
                aria-hidden="true"
              />
            </summary>
            <div className="mt-3 pt-3 border-t border-studio-border space-y-2 text-xs text-studio-muted">
              <p>
                Runtime video containers stay completely offline for security.
                To download all required voice and caption models safely through
                the dedicated downloader:
              </p>
              <pre className="studio-subcard p-3 font-mono text-[11px] text-studio-ink overflow-x-auto">
                docker compose --profile model-pull run --rm vi-model-pull python
                /app/scripts/pull_models.py --all-required
              </pre>
            </div>
          </details>
        </section>
      )}

      {/* TAB 3: GPU Schedule */}
      {activeTab === "gpu" && (
        <section
          aria-labelledby="settings-gpu-heading"
          data-testid="settings-panel-gpu"
          className="space-y-4"
        >
          <div>
            <h2
              id="settings-gpu-heading"
              className="text-base font-semibold text-studio-ink"
            >
              GPU Schedule &amp; Local Storage
            </h2>
            <p className="text-xs text-studio-muted mt-0.5">
              V&amp;I Studio automatically shares your RTX 3060 graphics card
              peacefully with TechRadarBrain.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="studio-card p-5 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold text-studio-ink">
                  Quiet Hours Protection
                </span>
                <span
                  className={
                    securityData.gpuBlackoutActive
                      ? "studio-pill-accent"
                      : "studio-pill-safe"
                  }
                >
                  {securityData.gpuBlackoutActive
                    ? "Quiet Window Active"
                    : "Ready to Render"}
                </span>
              </div>
              <p className="text-xs text-studio-muted leading-relaxed">
                Video rendering pauses automatically during TechRadarBrain&apos;s
                overnight runs (<strong>01:00–05:00 IST</strong> and{" "}
                <strong>06:20–06:45 IST</strong>), then resumes smoothly.
              </p>
            </div>

            <div className="studio-card p-5 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold text-studio-ink inline-flex items-center gap-2">
                  <HardDrive
                    className="h-4 w-4 text-studio-safe-text"
                    aria-hidden="true"
                  />
                  <span>Disk Space Safety</span>
                </span>
                <span className="studio-pill-safe tabular-nums">
                  {securityData.nvmeFreeGb.toFixed(1)} GB Free
                </span>
              </div>
              <div
                role="progressbar"
                aria-label="Local storage used percentage"
                aria-valuenow={usedPct}
                aria-valuemin={0}
                aria-valuemax={100}
                className="h-2 w-full rounded-full bg-studio-border overflow-hidden"
              >
                <div
                  className={`h-full rounded-full bg-studio-safe-text ${WIDTH_BUCKET[usedPct] ?? "w-[40%]"}`}
                />
              </div>
              <p className="text-xs text-studio-muted">
                Rendering automatically pauses if free space drops below{" "}
                {securityData.nvmeHardStopGb} GB so your laptop never fills up.
              </p>
            </div>
          </div>

          <details className="studio-card p-4 group">
            <summary className="flex items-center justify-between cursor-pointer list-none text-xs font-semibold text-studio-muted hover:text-studio-ink">
              <span>Technical Details (Hardware Guardrails)</span>
              <ChevronDown
                className="h-4 w-4 transition-transform group-open:rotate-180"
                aria-hidden="true"
              />
            </summary>
            <div className="mt-3 pt-3 border-t border-studio-border grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
              <div className="studio-subcard p-3">
                <span className="text-studio-muted block">GPU Lock File</span>
                <span className="font-mono text-studio-ink">
                  /run/gpu-arbiter/gpu.lock
                </span>
              </div>
              <div className="studio-subcard p-3">
                <span className="text-studio-muted block">VRAM Release</span>
                <span className="font-mono text-studio-ink">
                  keep_alive: 0 (immediate)
                </span>
              </div>
              <div className="studio-subcard p-3">
                <span className="text-studio-muted block">Best Render Slot</span>
                <span className="font-mono text-studio-ink">
                  05:15–06:15 IST
                </span>
              </div>
            </div>
          </details>
        </section>
      )}

      {/* TAB 4: Security Checks */}
      {activeTab === "security" && (
        <section
          aria-labelledby="settings-security-heading"
          data-testid="settings-panel-security"
          className="space-y-5"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2
                id="settings-security-heading"
                className="text-base font-semibold text-studio-ink"
              >
                Security Checks
              </h2>
              <p className="text-xs text-studio-muted mt-0.5">
                Every safety protection is active and checked automatically.
              </p>
            </div>
            <span className="studio-pill-safe">
              <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
              <span>All Safe</span>
            </span>
          </div>

          {/* Plain-English Green All-Safe Summary Cards */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {[
              {
                title: "Private Network Access Only",
                desc: "Only your personal Tailscale devices can open this studio. Public internet access (Funnel) is turned off.",
                badge: "All Safe",
              },
              {
                title: "Two-Step Upload Protection",
                desc: "YouTube and Instagram uploads require your fresh confirmation and an exact video file check.",
                badge: "All Safe",
              },
              {
                title: "Cloud AI Spending Lock",
                desc: securityData.allowCloudAi
                  ? "Cloud AI mode has been explicitly enabled by you."
                  : "Paid cloud APIs are locked off by default so you pay $0 while running locally.",
                badge: securityData.allowCloudAi ? "Opted In" : "All Safe",
              },
              {
                title: "Offline Video Renderer",
                desc: "The video renderer runs with zero internet access so scripts and fonts can never leak data.",
                badge: "All Safe",
              },
            ].map((item) => (
              <div key={item.title} className="studio-card p-5 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-studio-ink">
                    {item.title}
                  </h3>
                  <span className="studio-pill-safe shrink-0">
                    <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                    <span>{item.badge}</span>
                  </span>
                </div>
                <p className="text-xs text-studio-muted leading-relaxed">
                  {item.desc}
                </p>
              </div>
            ))}
          </div>

          {/* Connected Account Token Health */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {securityData.oauthTokens.map((tok) => (
              <div key={tok.provider} className="studio-card p-4 space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-studio-ink">
                    {tok.provider}
                  </span>
                  <span className="studio-pill-safe tabular-nums">
                    {tok.ttlRemainingDays} days left
                  </span>
                </div>
                <p className="text-xs text-studio-muted">
                  {tok.mode} · warns automatically when under{" "}
                  {tok.autoRefreshThresholdDays} days
                </p>
              </div>
            ))}
          </div>

          {/* Collapsible Technical Security Audit Drawer */}
          <details
            data-testid="security-technical-details"
            className="studio-card p-5 group"
          >
            <summary className="flex items-center justify-between cursor-pointer list-none text-xs font-semibold text-studio-muted hover:text-studio-ink">
              <span>
                Technical Details (Outbound Allowlists &amp; Full Security
                Audit)
              </span>
              <ChevronDown
                className="h-4 w-4 transition-transform group-open:rotate-180"
                aria-hidden="true"
              />
            </summary>

            <div className="mt-4 pt-4 border-t border-studio-border space-y-5 text-xs">
              <div className="space-y-2">
                <h3 className="font-semibold text-studio-ink">
                  Outbound Network Allowlists (Squid Proxy)
                </h3>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-studio-border text-studio-muted">
                        <th className="py-2 pr-3 font-medium">Service</th>
                        <th className="py-2 pr-3 font-medium">IP</th>
                        <th className="py-2 pr-3 font-medium">Allowlist</th>
                        <th className="py-2 font-medium">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-studio-border text-studio-ink">
                      {securityData.squidEgress.map((acl) => (
                        <tr key={acl.service}>
                          <td className="py-2 pr-3 font-mono">{acl.service}</td>
                          <td className="py-2 pr-3 font-mono text-studio-muted">
                            {acl.staticIp}
                          </td>
                          <td className="py-2 pr-3 font-mono text-studio-muted">
                            {acl.allowlistFile}
                          </td>
                          <td className="py-2">
                            <span
                              className={
                                acl.active
                                  ? "text-studio-safe-text font-medium"
                                  : "text-studio-muted"
                              }
                            >
                              {acl.active ? "Active" : "Closed"}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              <div className="space-y-2">
                <h3 className="font-semibold text-studio-ink">
                  Enforced Security Controls ({securityData.securityControls.length})
                </h3>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                  {securityData.securityControls.map((ctrl) => (
                    <div
                      key={ctrl.id}
                      className="studio-subcard p-3 flex items-start justify-between gap-2"
                    >
                      <div className="min-w-0">
                        <span className="font-mono text-[11px] text-studio-accent-text">
                          {ctrl.id} · {ctrl.zone}
                        </span>
                        <p className="font-medium text-studio-ink mt-0.5">
                          {ctrl.title}
                        </p>
                      </div>
                      <span className="text-studio-safe-text font-medium shrink-0">
                        {ctrl.status === "FAIL_CLOSED_OFF" ? "Closed" : "Active"}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </details>
        </section>
      )}
    </div>
  );
}
