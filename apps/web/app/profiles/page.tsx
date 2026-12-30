import { headers } from "next/headers";
import { BookOpen, Clock, Layers, Mic, Radio } from "lucide-react";
import { StudioShell } from "@/components/StudioShell";
import { getStudioSnapshot } from "@/lib/bff/studio-data";
import { VERIFIED_OWNER_HEADER } from "@/lib/security/constants";

function formatGrammar(raw: string): string {
  return raw
    .replace(/_/g, " ")
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

export default async function ProfilesPage() {
  const hdrs = await headers();
  const ownerLogin =
    hdrs.get(VERIFIED_OWNER_HEADER) ??
    hdrs.get("tailscale-user-login") ??
    "owner@tailnet";
  const snapshot = getStudioSnapshot();

  return (
    <StudioShell
      activeNav="profiles"
      tierMode={snapshot.tierMode}
      allowCloudAi={snapshot.allowCloudAi}
      ownerLogin={ownerLogin}
    >
      <div className="space-y-8">
        <div className="space-y-1.5">
          <div className="inline-flex items-center gap-2 text-xs font-medium text-amber-400">
            <Layers className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Channels &amp; Originality</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-zinc-50">
            Channel Profiles
          </h1>
          <p className="text-sm text-zinc-400 max-w-2xl">
            Global English starter channels with distinct voice blends, safe warm-up
            cadence, and a 5-episode visual rotation ledger to stay YPP &amp; Reels original.
          </p>
        </div>

        <div className="space-y-6">
          {snapshot.profiles.map((profile) => (
            <section
              key={profile.profileId}
              aria-labelledby={`profile-${profile.profileId}`}
              className="studio-card p-6 space-y-6"
            >
              <div className="flex flex-col lg:flex-row lg:items-start lg:justify-between gap-5">
                <div className="space-y-2.5 max-w-2xl">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <h2
                      id={`profile-${profile.profileId}`}
                      className="text-lg font-semibold text-zinc-50"
                    >
                      {profile.displayName}
                    </h2>
                    <span className="studio-pill font-mono text-[11px]">
                      {profile.languageCode}
                    </span>
                  </div>
                  <p className="text-sm text-zinc-300">{profile.niche}</p>

                  <div className="flex flex-wrap gap-x-6 gap-y-2 pt-1 text-xs text-zinc-400">
                    <span className="inline-flex items-center gap-1.5">
                      <Radio className="h-3.5 w-3.5 text-zinc-400" aria-hidden="true" />
                      <span>{profile.sourcingMode}</span>
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <Mic className="h-3.5 w-3.5 text-amber-400" aria-hidden="true" />
                      <span className="font-mono text-zinc-200">{profile.voiceBlend}</span>
                    </span>
                  </div>
                </div>

                {/* Compact Cadence Card */}
                <div className="studio-subcard p-4 min-w-[260px] space-y-2 text-xs">
                  <div className="flex items-center gap-1.5 font-medium text-zinc-200">
                    <Clock className="h-3.5 w-3.5 text-zinc-400" aria-hidden="true" />
                    <span>Publishing Cadence</span>
                  </div>
                  <div className="flex justify-between text-zinc-400">
                    <span>Warm-Up Cap</span>
                    <span className="text-zinc-100 font-medium tabular-nums">
                      {profile.warmupCadence.maxPerDay}/day ·{" "}
                      {profile.warmupCadence.maxPerWeek}/wk
                    </span>
                  </div>
                  <div className="flex justify-between text-zinc-400">
                    <span>Schedule Jitter</span>
                    <span className="text-zinc-200 font-mono">
                      {profile.warmupCadence.jitterMinutes}
                    </span>
                  </div>
                  <div className="flex justify-between text-zinc-400">
                    <span>Auto-Publish</span>
                    <span className="text-amber-300 font-medium">
                      {profile.warmupCadence.autopublishEnabled
                        ? "On"
                        : "Off · Ticket Required"}
                    </span>
                  </div>
                </div>
              </div>

              {profile.loreBibleStatus && (
                <div
                  data-testid="scifi-lore-bible-banner"
                  className="rounded-xl border border-violet-400/25 bg-violet-500/[0.07] px-4 py-3 text-xs text-violet-200 flex items-center gap-2.5"
                >
                  <BookOpen className="h-4 w-4 text-violet-300 shrink-0" aria-hidden="true" />
                  <span>{profile.loreBibleStatus}</span>
                </div>
              )}

              <div className="space-y-3">
                <h3 className="text-xs font-medium text-zinc-400">
                  Recent Visual Rotation (Anti-Template Window)
                </h3>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                  {profile.recentGrammarHistory.map((item) => (
                    <div
                      key={item.episodeId}
                      className="studio-subcard p-3.5 space-y-2"
                    >
                      <div className="flex items-center justify-between text-[11px] tabular-nums">
                        <span className="text-zinc-400">{item.publishedDate}</span>
                        <span className="text-emerald-300 font-mono">
                          pHash d={item.pHashMinHamming}
                        </span>
                      </div>
                      <p className="font-mono text-xs text-zinc-200 truncate">
                        {item.episodeId}
                      </p>
                      <div className="flex flex-wrap gap-1.5">
                        {item.sequence.map((g, idx) => (
                          <span
                            key={`${item.episodeId}-${g}-${idx}`}
                            className="rounded-md bg-white/[0.04] border border-white/[0.06] px-2 py-0.5 text-[11px] text-zinc-300"
                          >
                            {formatGrammar(g)}
                          </span>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </section>
          ))}
        </div>
      </div>
    </StudioShell>
  );
}
