import { headers } from "next/headers";
import { Wand2 } from "lucide-react";
import { ConceptStudio } from "@/components/ConceptStudio";
import { StudioShell } from "@/components/StudioShell";
import { getStudioSnapshot } from "@/lib/bff/studio-data";
import { VERIFIED_OWNER_HEADER } from "@/lib/security/constants";

export default async function CreatePage() {
  const hdrs = await headers();
  const ownerLogin =
    hdrs.get(VERIFIED_OWNER_HEADER) ??
    hdrs.get("tailscale-user-login") ??
    "owner@tailnet";
  const snapshot = getStudioSnapshot();

  return (
    <StudioShell
      activeNav="create"
      tierMode={snapshot.tierMode}
      allowCloudAi={snapshot.allowCloudAi}
      ownerLogin={ownerLogin}
    >
      <div className="space-y-8">
        <div className="space-y-1.5">
          <div className="inline-flex items-center gap-2 text-xs font-medium text-amber-400">
            <Wand2 className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Concept Studio</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-zinc-50">
            Pick a Concept, Choose the Hook &amp; Render at 60fps
          </h1>
          <p className="text-sm text-zinc-400 max-w-2xl">
            Start from Bandit-ranked story clusters, read-only TechRadarBrain
            vault notes, air-gapped Sci-Fi Lore arcs, or custom topics — then
            steer hooks and beats before committing TUF GPU time.
          </p>
        </div>

        <ConceptStudio
          initialConcepts={snapshot.concepts}
          initialJobs={snapshot.recentJobs}
          allowCloudAi={snapshot.allowCloudAi}
          inGpuBlackout={snapshot.gpuStatus.inBlackoutWindow}
        />
      </div>
    </StudioShell>
  );
}
