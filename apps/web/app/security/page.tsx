import { headers } from "next/headers";
import { KeyRound, Lock, Network, ShieldCheck } from "lucide-react";
import { StudioShell } from "@/components/StudioShell";
import { getStudioSnapshot } from "@/lib/bff/studio-data";
import { VERIFIED_OWNER_HEADER } from "@/lib/security/constants";

export default async function SecurityPage() {
  const hdrs = await headers();
  const ownerLogin =
    hdrs.get(VERIFIED_OWNER_HEADER) ??
    hdrs.get("tailscale-user-login") ??
    "owner@tailnet";
  const snapshot = getStudioSnapshot();

  return (
    <StudioShell
      activeNav="security"
      tierMode={snapshot.tierMode}
      allowCloudAi={snapshot.allowCloudAi}
      ownerLogin={ownerLogin}
    >
      <div className="space-y-8">
        <div className="space-y-1.5">
          <div className="inline-flex items-center gap-2 text-xs font-medium text-emerald-400">
            <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Zero-Trust &amp; Coexistence</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-zinc-50">
            Security Posture
          </h1>
          <p className="text-sm text-zinc-400 max-w-2xl">
            Isolated container zones, per-client Squid egress on{" "}
            <span className="font-mono text-zinc-200">10.250.20.0/24</span>, and
            zero-conflict coexistence with TechRadarBrain on TUF jarvis.
          </p>
        </div>

        {/* Cloud Gate + OAuth TTL Summary */}
        <section
          aria-label="Cloud AI gate and OAuth token health"
          className="grid grid-cols-1 lg:grid-cols-3 gap-4"
        >
          <div className="studio-card p-5 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-xs font-medium text-zinc-400">
                <Lock className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
                <span>Cloud AI Gate</span>
              </span>
              <span
                data-testid="cloud-ai-gate-badge"
                className={
                  snapshot.allowCloudAi
                    ? "rounded-full bg-violet-500/15 border border-violet-400/30 px-2.5 py-0.5 font-mono text-[11px] text-violet-200"
                    : "rounded-full bg-emerald-500/10 border border-emerald-400/20 px-2.5 py-0.5 font-mono text-[11px] text-emerald-300"
                }
              >
                VI_ALLOW_CLOUD_AI={String(snapshot.allowCloudAi)}
              </span>
            </div>
            <p className="text-base font-semibold text-zinc-50">
              {snapshot.allowCloudAi ? "Tier 2 Active" : "Local-Only ($0 Spend)"}
            </p>
            <p className="text-xs text-zinc-400 leading-relaxed">
              Cloud providers remain unregistered and Squid egress stays closed
              until explicitly opted in.
            </p>
          </div>

          {snapshot.oauthTokens.map((tok) => (
            <div key={tok.provider} className="studio-card p-5 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-xs font-medium text-zinc-400">
                  <KeyRound className="h-3.5 w-3.5 text-amber-400" aria-hidden="true" />
                  <span>OAuth TTL</span>
                </span>
                <span className="rounded-full bg-emerald-500/10 border border-emerald-400/20 px-2.5 py-0.5 font-mono text-[11px] text-emerald-300 tabular-nums">
                  {tok.ttlRemainingDays}d left
                </span>
              </div>
              <p className="text-sm font-semibold text-zinc-50">{tok.provider}</p>
              <p className="font-mono text-[11px] text-zinc-400 truncate">
                {tok.secretMount}
              </p>
              <p className="text-xs text-zinc-400">
                {tok.mode} · warns at ≤{tok.autoRefreshThresholdDays}d
              </p>
            </div>
          ))}
        </section>

        {/* Dedicated vi-squid Egress Matrix */}
        <section aria-labelledby="squid-egress-heading" className="studio-card overflow-hidden">
          <div className="px-6 py-4 border-b border-white/[0.06] flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Network className="h-4 w-4 text-amber-400" aria-hidden="true" />
              <div>
                <h2
                  id="squid-egress-heading"
                  className="text-sm font-semibold text-zinc-100"
                >
                  Per-Client Squid Egress Allowlists
                </h2>
                <p className="text-xs text-zinc-400">
                  Dedicated vi-squid (10.250.20.2:3128) · HTTPS CONNECT :443 only
                </p>
              </div>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-white/[0.06] text-zinc-400 bg-white/[0.015]">
                  <th className="py-3 pl-6 pr-4 font-medium">Service</th>
                  <th className="py-3 pr-4 font-medium">Static IP</th>
                  <th className="py-3 pr-4 font-medium">Allowlist</th>
                  <th className="py-3 pr-4 font-medium">Domains</th>
                  <th className="py-3 pr-4 font-medium">State</th>
                  <th className="py-3 pr-6 font-medium">Pinned Sample</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.05] text-zinc-200">
                {snapshot.squidEgress.map((acl) => (
                  <tr key={acl.service} className="hover:bg-white/[0.02] transition-colors">
                    <td className="py-3 pl-6 pr-4 font-mono font-medium text-zinc-100">
                      {acl.service}
                    </td>
                    <td className="py-3 pr-4 font-mono text-zinc-300">
                      {acl.staticIp}
                    </td>
                    <td className="py-3 pr-4 font-mono text-zinc-400">
                      {acl.allowlistFile}
                    </td>
                    <td className="py-3 pr-4 font-mono tabular-nums text-zinc-200">
                      {acl.domainCount}
                    </td>
                    <td className="py-3 pr-4">
                      <span
                        className={
                          acl.active
                            ? "inline-flex items-center gap-1.5 text-emerald-300 font-medium"
                            : "inline-flex items-center gap-1.5 text-zinc-500 font-medium"
                        }
                      >
                        <span
                          className={
                            acl.active
                              ? "h-1.5 w-1.5 rounded-full bg-emerald-400"
                              : "h-1.5 w-1.5 rounded-full bg-zinc-600"
                          }
                          aria-hidden="true"
                        />
                        {acl.active ? "Active" : "Closed"}
                      </span>
                    </td>
                    <td className="py-3 pr-6 font-mono text-[11px] text-zinc-400">
                      {acl.exampleDomains}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        {/* Clean VSEC Controls Ledger */}
        <section aria-labelledby="vsec-ledger-heading" className="studio-card p-6 space-y-4">
          <div>
            <h2
              id="vsec-ledger-heading"
              className="text-sm font-semibold text-zinc-100"
            >
              Active Security Controls (VSEC-01..VSEC-40)
            </h2>
            <p className="text-xs text-zinc-400 mt-0.5">
              Enforced across container policies, Squid ACLs, Falco rules, and CI gates
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {snapshot.securityControls.map((ctrl) => (
              <div
                key={ctrl.id}
                className="studio-subcard p-4 flex items-start justify-between gap-3"
              >
                <div className="space-y-1 min-w-0">
                  <div className="flex items-center gap-2 text-[11px] font-mono">
                    <span className="text-amber-400 font-medium">{ctrl.id}</span>
                    <span className="text-zinc-600">·</span>
                    <span className="text-zinc-400">{ctrl.zone}</span>
                  </div>
                  <h3 className="text-xs font-medium text-zinc-100">
                    {ctrl.title}
                  </h3>
                  <p className="font-mono text-[11px] text-zinc-400 truncate">
                    {ctrl.verification}
                  </p>
                </div>
                <span className="shrink-0 inline-flex items-center gap-1.5 text-[11px] font-medium text-emerald-300">
                  <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" aria-hidden="true" />
                  {ctrl.status === "FAIL_CLOSED_OFF" ? "Closed" : "Active"}
                </span>
              </div>
            ))}
          </div>
        </section>
      </div>
    </StudioShell>
  );
}
