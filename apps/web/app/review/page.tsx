import { headers } from "next/headers";
import { Clapperboard } from "lucide-react";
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
      <div className="space-y-8">
        <div className="space-y-1.5">
          <div className="inline-flex items-center gap-2 text-xs font-medium text-amber-400">
            <Clapperboard className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Review &amp; Approval</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-zinc-50">
            Episode Workbench
          </h1>
          <p className="text-sm text-zinc-400 max-w-2xl">
            Preview 9:16 vertical and 16:9 widescreen masters, inspect automated QA
            and license checks, then confirm release with a single-use owner ticket.
          </p>
        </div>

        <ReviewWorkbench initialCandidates={snapshot.reviewQueue} />
      </div>
    </StudioShell>
  );
}
