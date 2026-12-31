import { StudioShell } from "@/components/StudioShell";
import { ReviewWorkbench } from "@/components/ReviewWorkbench";
import {
  fetchLiveEpisodes,
  fetchLiveOverview,
  resolveOwnerLogin,
} from "@/lib/bff/server-client";

interface ReviewPageProps {
  searchParams?: Promise<{ episode?: string }>;
}

export default async function ReviewPage({ searchParams }: ReviewPageProps) {
  const ownerLogin = await resolveOwnerLogin();
  const resolvedParams = searchParams ? await searchParams : {};
  const [overview, episodesResult] = await Promise.all([
    fetchLiveOverview(ownerLogin),
    fetchLiveEpisodes(ownerLogin),
  ]);

  return (
    <StudioShell
      activeNav="videos"
      tierMode={overview.tierMode}
      allowCloudAi={overview.allowCloudAi}
      ownerLogin={ownerLogin}
    >
      <div className="space-y-6">
        <div className="space-y-1">
          <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-studio-ink">
            Videos
          </h1>
          <p className="text-sm text-studio-muted max-w-2xl">
            Watch your finished videos, rate them to help the AI improve, and
            approve when you are ready to save or schedule an upload.
          </p>
        </div>

        <ReviewWorkbench
          initialCandidates={episodesResult.episodes}
          initialSelectedEpisodeId={resolvedParams.episode}
        />
      </div>
    </StudioShell>
  );
}
