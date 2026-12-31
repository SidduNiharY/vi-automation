import { SettingsTabs } from "@/components/SettingsTabs";
import { StudioShell } from "@/components/StudioShell";
import {
  fetchLiveModels,
  fetchLiveSecurity,
  resolveOwnerLogin,
} from "@/lib/bff/server-client";

export default async function ProfilesPage() {
  const ownerLogin = await resolveOwnerLogin();
  const [securityData, modelsData] = await Promise.all([
    fetchLiveSecurity(ownerLogin),
    fetchLiveModels(ownerLogin),
  ]);

  return (
    <StudioShell
      activeNav="settings"
      tierMode={securityData.tierMode}
      allowCloudAi={securityData.allowCloudAi}
      ownerLogin={ownerLogin}
    >
      <div className="space-y-6">
        <div className="space-y-1">
          <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-studio-ink">
            Settings · Channels
          </h1>
          <p className="text-sm text-studio-muted max-w-2xl">
            Manage your channel styles, voice setups, and daily posting limits.
          </p>
        </div>

        <SettingsTabs
          initialTab="channels"
          securityData={securityData}
          modelsData={modelsData}
        />
      </div>
    </StudioShell>
  );
}
