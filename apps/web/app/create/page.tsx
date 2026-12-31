import { StudioShell } from "@/components/StudioShell";
import { ConceptStudio } from "@/components/ConceptStudio";
import {
  fetchLiveConcepts,
  fetchLiveOverview,
  resolveOwnerLogin,
} from "@/lib/bff/server-client";

export default async function CreatePage() {
  const ownerLogin = await resolveOwnerLogin();
  const [overview, conceptsResult] = await Promise.all([
    fetchLiveOverview(ownerLogin),
    fetchLiveConcepts(ownerLogin),
  ]);

  return (
    <StudioShell
      activeNav="create"
      tierMode={overview.tierMode}
      allowCloudAi={overview.allowCloudAi}
      ownerLogin={ownerLogin}
    >
      <div className="space-y-6">
        <div className="space-y-1">
          <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-studio-ink">
            Create New Video
          </h1>
          <p className="text-sm text-studio-muted max-w-2xl">
            Follow four simple steps to turn your topic into a finished 60fps
            video ready to watch and approve.
          </p>
        </div>

        <ConceptStudio
          initialConcepts={conceptsResult.concepts}
          initialJobs={overview.recentJobs}
          allowCloudAi={overview.allowCloudAi}
          inGpuBlackout={overview.gpuBlackoutActive}
        />
      </div>
    </StudioShell>
  );
}
