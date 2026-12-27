import { headers } from "next/headers";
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
        <div className="border-b border-studio-border pb-5">
          <p className="font-mono text-xs uppercase tracking-widest text-amber-300">
            05 · Security &amp; TechRadarBrain Coexistence Posture
          </p>
          <h1 className="mt-1 text-2xl sm:text-3xl font-bold tracking-tight text-slate-50">
            VSEC-01..VSEC-40 Controls, Per-Client Squid ACLs &amp; OAuth TTLs
          </h1>
          <p className="mt-1.5 text-sm text-slate-300 max-w-3xl">
            Zero-conflict coexistence on jarvis alongside TechRadarBrain: disjoint loopback ports (18300–18301), disjoint subnet (10.250.20.0/24), Falco 30/40-vi drop-ins, and isolated Z3-Pub OAuth secrets.
          </p>
        </div>

        {/* Cloud AI Gate + OAuth Token TTL Countdowns */}
        <section
          aria-label="Cloud AI gate and OAuth token health"
          className="grid grid-cols-1 lg:grid-cols-3 gap-4"
        >
          <div className="rounded-xl border border-studio-border bg-studio-panel p-5 space-y-2">
            <div className="flex items-center justify-between">
              <span className="font-mono text-xs text-slate-400">
                VSEC-28 CLOUD AI GATE
              </span>
              <span
                data-testid="cloud-ai-gate-badge"
                className={
                  snapshot.allowCloudAi
                    ? "rounded bg-violet-500/20 px-2 py-0.5 font-mono text-xs text-violet-200"
                    : "rounded bg-emerald-500/20 px-2 py-0.5 font-mono text-xs text-emerald-300"
                }
              >
                VI_ALLOW_CLOUD_AI={String(snapshot.allowCloudAi)}
              </span>
            </div>
            <p className="text-base font-bold text-slate-100">
              {snapshot.allowCloudAi
                ? "Tier 2 Opt-In Active (vi-cloud-ai .14)"
                : "Fail-Closed Local-Only ($0 API Spend)"}
            </p>
            <p className="text-xs text-slate-400">
              Tier 2 cloud adapters remain unregistered in Python and allow_cloud_ai.txt remains comments-only until explicitly enabled.
            </p>
          </div>

          {snapshot.oauthTokens.map((tok) => (
            <div
              key={tok.provider}
              className="rounded-xl border border-studio-border bg-studio-panel p-5 space-y-2"
            >
              <div className="flex items-center justify-between">
                <span className="font-mono text-xs text-slate-400">
                  OAUTH TTL MONITOR
                </span>
                <span className="rounded bg-emerald-500/20 px-2 py-0.5 font-mono text-xs text-emerald-300">
                  {tok.ttlRemainingDays}d Remaining
                </span>
              </div>
              <p className="text-sm font-bold text-slate-100">{tok.provider}</p>
              <p className="font-mono text-[11px] text-amber-200">
                {tok.secretMount}
              </p>
              <p className="text-xs text-slate-400">
                {tok.mode} (alert threshold: &lt;={tok.autoRefreshThresholdDays}d).
              </p>
            </div>
          ))}
        </section>

        {/* Dedicated vi-squid Per-Client Egress Matrix */}
        <section
          aria-labelledby="squid-egress-heading"
          className="rounded-xl border border-studio-border bg-studio-panel p-6 space-y-4"
        >
          <div>
            <h2
              id="squid-egress-heading"
              className="text-base font-semibold text-slate-100"
            >
              Dedicated vi-squid (10.250.20.2:3128) Per-Client Source-IP Allowlists
            </h2>
            <p className="text-xs text-slate-400">
              HTTPS CONNECT :443 only · Blocks RFC1918, loopback, link-local, metadata, and Tailscale CGNAT · Zero sharing of TechRadarBrain&apos;s 10.250.10.2 proxy.
            </p>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-studio-border font-mono text-slate-400">
                  <th className="py-2.5 pr-4">Service</th>
                  <th className="py-2.5 pr-4">Static IP</th>
                  <th className="py-2.5 pr-4">ACL File</th>
                  <th className="py-2.5 pr-4">Domains</th>
                  <th className="py-2.5 pr-4">Status</th>
                  <th className="py-2.5">Pinned Destination Sample</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-studio-border/60 text-slate-200">
                {snapshot.squidEgress.map((acl) => (
                  <tr key={acl.service}>
                    <td className="py-2.5 pr-4 font-mono font-semibold text-slate-100">
                      {acl.service}
                    </td>
                    <td className="py-2.5 pr-4 font-mono text-cyan-200">
                      {acl.staticIp}
                    </td>
                    <td className="py-2.5 pr-4 font-mono text-amber-200">
                      {acl.allowlistFile}
                    </td>
                    <td className="py-2.5 pr-4 font-mono">{acl.domainCount}</td>
                    <td className="py-2.5 pr-4">
                      <span
                        className={
                          acl.active
                            ? "rounded bg-emerald-500/15 px-2 py-0.5 font-mono text-[11px] text-emerald-300"
                            : "rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-slate-400"
                        }
                      >
                        {acl.active ? "ACTIVE" : "DISABLED"}
                      </span>
                    </td>
                    <td className="py-2.5 font-mono text-[11px] text-slate-300">
                      {acl.exampleDomains}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        {/* VSEC-01..VSEC-40 Controls Ledger */}
        <section
          aria-labelledby="vsec-ledger-heading"
          className="rounded-xl border border-studio-border bg-studio-panel p-6 space-y-4"
        >
          <h2
            id="vsec-ledger-heading"
            className="text-base font-semibold text-slate-100"
          >
            VSEC-01..VSEC-40 Security &amp; Coexistence Control Matrix
          </h2>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
            {snapshot.securityControls.map((ctrl) => (
              <div
                key={ctrl.id}
                className="rounded-lg border border-studio-border bg-studio-elevated/60 p-4 space-y-1.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs font-bold text-amber-200">
                    {ctrl.id} · {ctrl.zone}
                  </span>
                  <span className="rounded bg-emerald-500/15 px-2 py-0.5 font-mono text-[11px] text-emerald-300">
                    {ctrl.status}
                  </span>
                </div>
                <h3 className="text-xs font-semibold text-slate-100">
                  {ctrl.title}
                </h3>
                <p className="font-mono text-[11px] text-slate-400">
                  Gate: {ctrl.verification}
                </p>
              </div>
            ))}
          </div>
        </section>
      </div>
    </StudioShell>
  );
}
