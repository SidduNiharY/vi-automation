"use client";

import { useState } from "react";
import { CheckCircle2, Trophy } from "lucide-react";

export function StudioAbWinnerForm() {
  const [episodeId, setEpisodeId] = useState<string>(
    "ep-2026-1226-zero-trust-sandboxes",
  );
  const [winnerVariant, setWinnerVariant] = useState<string>("curiosity_gap");
  const [loserVariant, setLoserVariant] = useState<string>("bold_stat_diagram");
  const [watchSharePct, setWatchSharePct] = useState<string>("58.4");
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [isBusy, setIsBusy] = useState<boolean>(false);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsBusy(true);
    setStatusMessage(null);
    try {
      const res = await fetch("/api/v1/analytics/ab-winner", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          episode_id: episodeId.trim(),
          winner_variant: winnerVariant,
          loser_variant: loserVariant,
          watch_time_share_pct: Number(watchSharePct) || 50.0,
        }),
      });
      const data = (await res.json()) as { pref_id?: string; detail?: string };
      if (!res.ok) {
        setStatusMessage(
          data.detail ?? `Failed to record A/B winner (HTTP ${res.status}).`,
        );
        return;
      }
      setStatusMessage(
        `Recorded YouTube Studio Test & Compare winner (${winnerVariant} > ${loserVariant}) as ${data.pref_id ?? "preference"}.`,
      );
    } catch {
      setStatusMessage("Network error saving YouTube Test & Compare winner.");
    } finally {
      setIsBusy(false);
    }
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="studio-card p-5 space-y-4"
      data-testid="studio-ab-winner-form"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="inline-flex items-center gap-2">
          <Trophy className="h-4 w-4 text-amber-400" aria-hidden="true" />
          <h3 className="text-sm font-semibold text-zinc-100">
            Record YouTube Studio Test &amp; Compare Winner
          </h3>
        </div>
        <span className="text-xs text-zinc-400">
          Writes pairwise preference into vi.human_preferences
        </span>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs">
        <label className="space-y-1 block">
          <span className="text-zinc-400">Episode ID</span>
          <input
            type="text"
            value={episodeId}
            onChange={(e) => setEpisodeId(e.target.value)}
            className="w-full rounded-lg border border-white/[0.1] bg-studio-bg px-2.5 py-1.5 font-mono text-xs text-zinc-100"
          />
        </label>
        <label className="space-y-1 block">
          <span className="text-zinc-400">Winning Thumbnail Variant</span>
          <select
            value={winnerVariant}
            onChange={(e) => setWinnerVariant(e.target.value)}
            className="w-full rounded-lg border border-white/[0.1] bg-studio-bg px-2.5 py-1.5 text-xs text-zinc-100"
          >
            <option value="curiosity_gap">Curiosity Gap</option>
            <option value="bold_stat_diagram">Bold Stat / Diagram</option>
            <option value="dramatic_contrast">Dramatic Contrast</option>
          </select>
        </label>
        <label className="space-y-1 block">
          <span className="text-zinc-400">Runner-Up Variant</span>
          <select
            value={loserVariant}
            onChange={(e) => setLoserVariant(e.target.value)}
            className="w-full rounded-lg border border-white/[0.1] bg-studio-bg px-2.5 py-1.5 text-xs text-zinc-100"
          >
            <option value="bold_stat_diagram">Bold Stat / Diagram</option>
            <option value="curiosity_gap">Curiosity Gap</option>
            <option value="dramatic_contrast">Dramatic Contrast</option>
          </select>
        </label>
        <label className="space-y-1 block">
          <span className="text-zinc-400">Watch-Time Share (%)</span>
          <input
            type="number"
            step="0.1"
            min="34"
            max="100"
            value={watchSharePct}
            onChange={(e) => setWatchSharePct(e.target.value)}
            className="w-full rounded-lg border border-white/[0.1] bg-studio-bg px-2.5 py-1.5 font-mono text-xs text-zinc-100"
          />
        </label>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2">
        {statusMessage ? (
          <span className="inline-flex items-center gap-1.5 text-xs text-emerald-300">
            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
            {statusMessage}
          </span>
        ) : (
          <span className="text-xs text-zinc-400">
            Manual capture bridges YouTube Studio&apos;s UI-only Test &amp; Compare results into RL.
          </span>
        )}
        <button
          type="submit"
          disabled={isBusy}
          className="rounded-xl bg-amber-500 px-3.5 py-2 text-xs font-semibold text-zinc-950 hover:bg-amber-400 disabled:opacity-50"
        >
          Save A/B Winner
        </button>
      </div>
    </form>
  );
}
