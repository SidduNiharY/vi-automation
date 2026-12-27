import { headers } from "next/headers";
import { StudioShell } from "@/components/StudioShell";
import { getStudioSnapshot } from "@/lib/bff/studio-data";
import { VERIFIED_OWNER_HEADER } from "@/lib/security/constants";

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
        <div className="border-b border-studio-border pb-5">
          <p className="font-mono text-xs uppercase tracking-widest text-amber-300">
            03 · Channel Profiles &amp; Anti-Template Rotation Ledger
          </p>
          <h1 className="mt-1 text-2xl sm:text-3xl font-bold tracking-tight text-slate-50">
            Global English Starter Profiles, Lore Bible &amp; Warm-Up Cadence
          </h1>
          <p className="mt-1.5 text-sm text-slate-300 max-w-3xl">
            Enforces &gt;=2 (Shorts) / &gt;=3 (Long-Form) visual grammars, rejects repeating any of the last 5 scene sequences, and protects new channels with warm-up limits + jitter.
          </p>
        </div>

        <div className="space-y-6">
          {snapshot.profiles.map((profile) => (
            <section
              key={profile.profileId}
              aria-labelledby={`profile-${profile.profileId}`}
              className="rounded-xl border border-studio-border bg-studio-panel p-6 space-y-5"
            >
              <div className="flex flex-col lg:flex-row lg:items-start lg:justify-between gap-4">
                <div className="space-y-1.5">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <h2
                      id={`profile-${profile.profileId}`}
                      className="text-lg font-bold text-slate-100"
                    >
                      {profile.displayName}
                    </h2>
                    <span className="rounded border border-amber-400/30 bg-amber-500/10 px-2.5 py-0.5 font-mono text-xs text-amber-200">
                      {profile.profileId} · {profile.languageCode}
                    </span>
                  </div>
                  <p className="text-sm text-slate-300">{profile.niche}</p>
                  <p className="text-xs text-slate-400">
                    <strong className="text-slate-200">Sourcing Mode:</strong>{" "}
                    {profile.sourcingMode}
                  </p>
                  <p className="text-xs text-slate-400">
                    <strong className="text-slate-200">Blended Channel Voice (U6):</strong>{" "}
                    <span className="font-mono text-cyan-200">
                      {profile.voiceBlend}
                    </span>
                  </p>
                </div>

                <div className="rounded-lg border border-studio-border bg-studio-bg p-3.5 min-w-[260px] space-y-1.5 text-xs">
                  <div className="font-mono text-[11px] uppercase tracking-wider text-slate-400">
                    Warm-Up Cadence &amp; Jitter Guard
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400">Daily / Weekly Cap:</span>
                    <span className="font-mono text-slate-100">
                      {profile.warmupCadence.maxPerDay}/day ·{" "}
                      {profile.warmupCadence.maxPerWeek}/wk
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400">Publish Jitter:</span>
                    <span className="font-mono text-cyan-200">
                      {profile.warmupCadence.jitterMinutes}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400">Zero-Touch Autopublish:</span>
                    <span className="font-mono text-amber-300">
                      {profile.warmupCadence.autopublishEnabled
                        ? "ENABLED"
                        : "OFF (Ticket Required)"}
                    </span>
                  </div>
                </div>
              </div>

              {profile.loreBibleStatus && (
                <div
                  data-testid="scifi-lore-bible-banner"
                  className="rounded-lg border border-violet-400/40 bg-violet-500/10 p-3.5 font-mono text-xs text-violet-200"
                >
                  Profile 3 Lore &amp; Character Bible: {profile.loreBibleStatus}
                </div>
              )}

              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2.5">
                  Recent Visual-Grammar Rotation Ledger (5-Episode Anti-Repeat Window)
                </h3>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                  {profile.recentGrammarHistory.map((item) => (
                    <div
                      key={item.episodeId}
                      className="rounded-lg border border-studio-border bg-studio-elevated/60 p-3 space-y-1.5"
                    >
                      <div className="flex items-center justify-between font-mono text-[11px]">
                        <span className="text-slate-300">{item.publishedDate}</span>
                        <span className="text-emerald-300">
                          pHash min d={item.pHashMinHamming}
                        </span>
                      </div>
                      <p className="font-mono text-xs text-amber-200 truncate">
                        {item.episodeId}
                      </p>
                      <p className="font-mono text-[11px] text-cyan-200">
                        {item.sequence.join(" -> ")}
                      </p>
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
