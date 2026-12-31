import { SettingsTabs, type SettingsSubTab } from "@/components/SettingsTabs";
import { StudioShell } from "@/components/StudioShell";
import {
  fetchLiveModels,
  fetchLiveSecurity,
  resolveOwnerLogin,
} from "@/lib/bff/server-client";

interface SettingsPageProps {
  searchParams?: Promise<{ tab?: string }>;
}

const VALID_TABS = new Set<SettingsSubTab>([
  "channels",
  "models",
  "gpu",
  "security",
]);

export default async function SettingsPage({ searchParams }: SettingsPageProps) {
  const ownerLogin = await resolveOwnerLogin();
  const resolved = searchParams ? await searchParams : {};
  const requestedTab =
    resolved.tab && VALID_TABS.has(resolved.tab as SettingsSubTab)
      ? (resolved.tab as SettingsSubTab)
      : "channels";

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
            Settings
          </h1>
          <p className="text-sm text-studio-muted max-w-2xl">
            Manage your channels, local AI models, quiet GPU hours, and privacy
            checks in one place.
          </p>
        </div>

        <SettingsTabs
          initialTab={requestedTab}
          securityData={securityData}
          modelsData={modelsData}
        />
      </div>
    </StudioShell>
  );
}
