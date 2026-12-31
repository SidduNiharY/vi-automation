"use client";

import { useState } from "react";
import { CheckCircle2, Trophy } from "lucide-react";

export function StudioAbWinnerForm() {
  const [episodeId, setEpisodeId] = useState<string>("");
  const [winnerVariant, setWinnerVariant] = useState<string>("curiosity_gap");
  const [loserVariant, setLoserVariant] = useState<string>("bold_stat_diagram");
  const [watchSharePct, setWatchSharePct] = useState<string>("58.4");
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [isBusy, setIsBusy] = useState<boolean>(false);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!episodeId.trim()) {
      setStatusMessage("Please enter a video name or ID first.");
      return;
    }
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
          data.detail ?? `Could not save winner (HTTP ${res.status}).`,
        );
        return;
      }
      setStatusMessage(
        "Saved! The studio will favor this winning thumbnail style on future videos.",
      );
    } catch {
      setStatusMessage("Could not reach the studio server right now.");
    } finally {
      setIsBusy(false);
    }
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="studio-card p-6 space-y-4"
      data-testid="studio-ab-winner-form"
    >
      <div className="space-y-1">
        <div className="inline-flex items-center gap-2">
          <Trophy
            className="h-4 w-4 text-studio-accent-text"
            aria-hidden="true"
          />
          <h2 className="text-base font-semibold text-studio-ink">
            Record YouTube A/B Winner
          </h2>
        </div>
        <p className="text-xs text-studio-muted">
          Ran a thumbnail test in YouTube Studio? Tell your local AI which style
          won so future thumbnails get more clicks.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
        <label className="space-y-1.5 block">
          <span className="font-medium text-studio-ink block">Video ID</span>
          <input
            type="text"
            value={episodeId}
            onChange={(e) => setEpisodeId(e.target.value)}
            placeholder="e.g., ep-20261231-ab12cd34"
            className="studio-input text-xs py-2"
          />
        </label>
        <label className="space-y-1.5 block">
          <span className="font-medium text-studio-ink block">
            Winning Style
          </span>
          <select
            value={winnerVariant}
            onChange={(e) => setWinnerVariant(e.target.value)}
            className="studio-input text-xs py-2"
          >
            <option value="curiosity_gap">Curiosity Question</option>
            <option value="bold_stat_diagram">Bold Fact / Chart</option>
            <option value="dramatic_contrast">High-Contrast Visual</option>
          </select>
        </label>
        <label className="space-y-1.5 block">
          <span className="font-medium text-studio-ink block">
            Runner-Up Style
          </span>
          <select
            value={loserVariant}
            onChange={(e) => setLoserVariant(e.target.value)}
            className="studio-input text-xs py-2"
          >
            <option value="bold_stat_diagram">Bold Fact / Chart</option>
            <option value="curiosity_gap">Curiosity Question</option>
            <option value="dramatic_contrast">High-Contrast Visual</option>
          </select>
        </label>
        <label className="space-y-1.5 block">
          <span className="font-medium text-studio-ink block">
            Watch-Time Share (%)
          </span>
          <input
            type="number"
            step="0.1"
            min="34"
            max="100"
            value={watchSharePct}
            onChange={(e) => setWatchSharePct(e.target.value)}
            className="studio-input text-xs py-2 tabular-nums"
          />
        </label>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
        {statusMessage ? (
          <span className="inline-flex items-center gap-1.5 text-xs text-studio-safe-text">
            <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{statusMessage}</span>
          </span>
        ) : (
          <span className="text-xs text-studio-muted">
            Saves directly into your local preference history.
          </span>
        )}
        <button
          type="submit"
          disabled={isBusy}
          className="studio-btn-primary py-2 px-4 text-xs"
        >
          Save Winner
        </button>
      </div>
    </form>
  );
}
