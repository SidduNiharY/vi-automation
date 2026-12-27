import { headers } from "next/headers";
import { ReviewWorkbench } from "@/components/ReviewWorkbench";
import { StudioShell } from "@/components/StudioShell";
import { getStudioSnapshot } from "@/lib/bff/studio-data";
import { VERIFIED_OWNER_HEADER } from "@/lib/security/constants";

export default async function ReviewPage() {
  const hdrs = await headers();
  const ownerLogin =
    hdrs.get(VERIFIED_OWNER_HEADER) ??
    hdrs.get("tailscale-user-login") ??
    "owner@tailnet";
  const snapshot = getStudioSnapshot();

  return (
    <StudioShell
      activeNav="review"
      tierMode={snapshot.tierMode}
      allowCloudAi={snapshot.allowCloudAi}
      ownerLogin={ownerLogin}
    >
      <div className="space-y-6">
        <div className="border-b border-studio-border pb-5">
          <p className="font-mono text-xs uppercase tracking-widest text-amber-300">
            02 · Approval Inbox &amp; Studio Player
          </p>
          <h1 className="mt-1 text-2xl sm:text-3xl font-bold tracking-tight text-slate-50">
            Multi-Format QA Inspection &amp; Two-Step Ticket Vault
          </h1>
          <p className="mt-1.5 text-sm text-slate-300 max-w-3xl">
            Inspect 16:9 Long-Form and 9:16 Short/Reel masters, verify 5-layer QA metrics, audit VSEC-39 commercial licenses, and issue single-use owner confirmation tickets.
          </p>
        </div>

        <ReviewWorkbench initialCandidates={snapshot.reviewQueue} />
      </div>
    </StudioShell>
  );
}
