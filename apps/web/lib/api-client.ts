/**
 * Typed browser-side Studio API client helpers for Phase 14 3D Stage Blocking.
 * Zero external dependencies; fail-soft on 404/network errors so ReviewWorkbench never breaks.
 */

export interface StageBlockingCharacter {
  actorId: string;
  rig: string;
  outfit?: string;
  positionAnchor?: string;
  actionClip: string;
  emotion?: string;
  speaks: boolean;
}

export interface StageBlockingProp {
  propId: string;
  assetType: string;
  motion?: string;
}

export interface StageBlockingShot {
  beatId: string;
  shotIndex: number;
  startSec: number;
  endSec: number;
  setId: string;
  cameraShotType: string;
  cameraMotion: string;
  lightingPreset?: string;
  audioTrackRef?: string | null;
  lipSyncActive: boolean;
  characters: StageBlockingCharacter[];
  props: StageBlockingProp[];
}

export interface EpisodeStageBlocking {
  schemaVersion: string;
  episodeId: string;
  title: string;
  studioStyle: string;
  renderMode: string;
  fps: number;
  shots: StageBlockingShot[];
}

function asObj(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}

function asStr(value: unknown, fallback = ""): string {
  return typeof value === "string" ? value : fallback;
}

function asNum(value: unknown, fallback = 0): number {
  return typeof value === "number" && Number.isFinite(value) ? value : fallback;
}

export function normalizeStageBlocking(
  raw: unknown,
): EpisodeStageBlocking | null {
  const obj = asObj(raw);
  const rawShots = Array.isArray(obj.shots) ? obj.shots : [];
  if (rawShots.length === 0) return null;

  const shots: StageBlockingShot[] = rawShots.map((item, idx) => {
    const rec = asObj(item);
    const rawChars = Array.isArray(rec.characters) ? rec.characters : [];
    const characters: StageBlockingCharacter[] = rawChars.map((ch, cIdx) => {
      const c = asObj(ch);
      return {
        actorId: asStr(
          c.character_id ?? c.characterId ?? c.actor_id ?? c.actorId,
          `char_${cIdx + 1}`,
        ),
        rig: asStr(c.rig, "stylized_male_a"),
        outfit: asStr(c.outfit) || undefined,
        positionAnchor:
          asStr(c.position_anchor ?? c.positionAnchor) || undefined,
        actionClip: asStr(c.action_clip ?? c.actionClip, "idle_breathe"),
        emotion: asStr(c.emotion) || undefined,
        speaks: Boolean(c.speaks),
      };
    });

    const rawProps = Array.isArray(rec.props) ? rec.props : [];
    const props: StageBlockingProp[] = rawProps.map((pr, pIdx) => {
      const p = asObj(pr);
      return {
        propId: asStr(p.prop_id ?? p.propId, `prop_${pIdx + 1}`),
        assetType: asStr(p.asset_type ?? p.assetType, "prop"),
        motion: asStr(p.motion) || undefined,
      };
    });

    const audioRef =
      typeof (rec.audio_track_ref ?? rec.audioTrackRef) === "string"
        ? String(rec.audio_track_ref ?? rec.audioTrackRef)
        : null;
    const lipSyncActive =
      characters.some((c) => c.speaks) || Boolean(audioRef);

    return {
      beatId: asStr(rec.beat_id ?? rec.beatId, `shot_${idx + 1}`),
      shotIndex: idx + 1,
      startSec: asNum(rec.start_s ?? rec.startSec, idx * 2.5),
      endSec: asNum(rec.end_s ?? rec.endSec, (idx + 1) * 2.5),
      setId: asStr(rec.set_id ?? rec.setId, "set_studio_limbo"),
      cameraShotType: asStr(
        rec.camera_shot_type ?? rec.cameraShotType,
        "medium_single",
      ),
      cameraMotion: asStr(rec.camera_motion ?? rec.cameraMotion, "static"),
      lightingPreset:
        asStr(rec.lighting_preset ?? rec.lightingPreset) || undefined,
      audioTrackRef: audioRef,
      lipSyncActive,
      characters,
      props,
    };
  });

  return {
    schemaVersion: asStr(obj.schema_version ?? obj.schemaVersion, "3.0"),
    episodeId: asStr(obj.episode_id ?? obj.episodeId),
    title: asStr(obj.title),
    studioStyle: asStr(obj.studio_style ?? obj.studioStyle, "explainer_3d"),
    renderMode: asStr(obj.render_mode ?? obj.renderMode, "stage_3d"),
    fps: asNum(obj.fps, 24),
    shots,
  };
}

export function formatBlockingToken(raw: string): string {
  return raw
    .replace(/^set_/, "")
    .replace(/[_-]+/g, " ")
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

export async function fetchEpisodeStageBlocking(
  episodeId: string,
  fetchImpl: typeof fetch = fetch,
): Promise<EpisodeStageBlocking | null> {
  if (!episodeId.trim()) return null;
  try {
    const res = await fetchImpl(
      `/api/studio/episodes/${encodeURIComponent(episodeId)}/blocking`,
      { cache: "no-store" },
    );
    if (!res.ok) return null;
    const payload: unknown = await res.json();
    return normalizeStageBlocking(payload);
  } catch {
    return null;
  }
}
