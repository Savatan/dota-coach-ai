export type Match = { match_id: string; game_build?: number; last_tick?: number };
export type MatchDetail = Match & { preferred_player_id: number | null; tick_interval_seconds?: number | null };
export type Player = { player_id: number | null; name: string | null; hero: string | null; team: number | null };
export type SelectablePlayer = Player & { player_id: number };
export type EpisodeSummary = {
  id: string; tick: number; game_time_seconds: number | null; kind: string; attacker_unit: string | null;
};
export type Actor = { is_illusion?: boolean | null; player_id: number | null; unit: string | null };
export type CombatEvent = {
  tick: number; time_seconds: number | null; kind: string; source: Actor | null; target: Actor | null;
  name: string | null; target_health?: number | null; damage_amount: number | null; damage_source: string | null;
};
export type Frame = {
  tick: number; replay_time_seconds: number | null;
  hero: { health: number | null; max_health: number | null; mana: number | null; max_mana?: number | null; level: number | null; life_state: string | null } | null;
  others: { player_id: number; hero: string | null; relation: 'ally' | 'enemy' | null; distance: number | null }[];
};
type SyncPoint = { tick: number; video_seconds: number };
export type Clip = {
  id: string; url: string; match_id: string; player_id: number; start_tick: number; end_tick: number;
  start_game_time_seconds: number | null; duration_seconds: number; sync_points: SyncPoint[];
};
export type Episode = EpisodeSummary & {
  render_enabled?: boolean;
  player_id: number; start_tick: number | null; end_tick: number | null; replay_time_seconds: number | null;
  frames: Frame[]; initial_frame?: Frame | null; events: CombatEvent[]; video: Clip | null; has_event_telemetry: boolean;
  observations?: { text: string; evidence_ticks: number[] }[];
};
export type ActionState = {
  mana_cost?: number | null;
  kind: 'ability' | 'item'; slot: number; observed_tick: number; entity_class: string | null;
  cooldown_seconds: number | null; charges: number | null; frozen_cooldown: boolean | null; indefinite_cooldown: boolean | null;
};

export function interpolate(points: SyncPoint[], value: number, from: keyof SyncPoint, to: keyof SyncPoint): number | null {
  if (!Number.isFinite(value)) return null;
  for (let index = 1; index < points.length; index += 1) {
    const a = points[index - 1];
    const b = points[index];
    if (value >= a[from] && value <= b[from] && b[from] > a[from]) {
      return a[to] + (value - a[from]) * (b[to] - a[to]) / (b[from] - a[from]);
    }
  }
  return null;
}

export function repeatBounds(clip: Clip, startTick: number, endTick: number, duration: number | null) {
  if (duration == null || !Number.isFinite(duration)) return null;
  const start = interpolate(clip.sync_points, Math.max(startTick, clip.start_tick), 'tick', 'video_seconds');
  const end = interpolate(clip.sync_points, Math.min(endTick, clip.end_tick), 'tick', 'video_seconds');
  if (start == null || end == null || start >= Math.min(end, duration)) return null;
  return { start, end: Math.min(end, duration) };
}

export function lessonWindow(episode: Episode, duration: number) {
  const { video, start_tick, end_tick, tick } = episode;
  if (!video || start_tick == null || end_tick == null) return null;
  const bounds = repeatBounds(video, start_tick, end_tick, duration);
  const checkpoint = interpolate(video.sync_points, tick, 'tick', 'video_seconds');
  if (!bounds || checkpoint == null || checkpoint < bounds.start || checkpoint > bounds.end) return null;
  const requestedEnd = interpolate(video.sync_points, end_tick, 'tick', 'video_seconds');
  const partial = start_tick < video.start_tick || requestedEnd == null || requestedEnd > duration;
  return { ...bounds, checkpoint, partial };
}

export type Lesson = NonNullable<ReturnType<typeof lessonWindow>>;

// A seek sets a new origin. Only continuous forward playback crosses a stop.
export function playbackStop(window: Lesson, previous: number, current: number) {
  if (previous < window.checkpoint && current >= window.checkpoint) return window.checkpoint;
  if (previous < window.end && current >= window.end) return window.end;
  return null;
}

export function frameAt(episode: Episode, tick: number, interval?: number | null) {
  const frame = episode.frames.findLast(f => f.tick <= tick) ?? episode.initial_frame;
  if (!frame || frame.tick > tick) return null;
  return frame.tick === tick || (interval != null && interval > 0 && (tick - frame.tick) * interval <= 2)
    ? frame : null;
}

export function observedCount(events: CombatEvent[], tick: number) {
  let low = 0, high = events.length;
  while (low < high) {
    const mid = Math.floor((low + high) / 2);
    if (events[mid].tick <= tick) low = mid + 1;
    else high = mid;
  }
  return low;
}

// Combat log health can be more recent than the latest one-second snapshot.
export function healthUpdate(events: CombatEvent[], count: number | null, frame: Frame | null,
  playerId: number, hero: string | null) {
  if (!frame?.hero || !hero || count == null) return null;
  for (let i = count - 1; i >= 0 && events[i].tick > frame.tick; --i) {
    const event = events[i];
    if (event.kind !== 'damage' || event.target?.player_id !== playerId ||
      event.target.unit !== hero || event.target.is_illusion !== false) continue;
    if (event.target_health == null || event.target_health < 0) return null;
    return { tick: event.tick, health: event.target_health };
  }
  return null;
}

export function clock(seconds: number | null | undefined, tenths = false): string {
  if (seconds == null || !Number.isFinite(seconds)) return '—';
  const scaled = tenths ? Math.floor(Math.abs(seconds) * 10 + 0.0001) : Math.floor(Math.abs(seconds));
  const whole = tenths ? Math.floor(scaled / 10) : scaled;
  return `${seconds < 0 && scaled !== 0 ? '−' : ''}${String(Math.floor(whole / 60)).padStart(2, '0')}:${String(whole % 60).padStart(2, '0')}${tenths ? `.${scaled % 10}` : ''}`;
}

const aliases: Record<string, string> = {
  skeleton_king: 'Wraith King', nevermore: 'Shadow Fiend', zuus: 'Zeus', furion: 'Nature’s Prophet',
  windrunner: 'Windranger', rattletrap: 'Clockwerk', shredder: 'Timbersaw', magnataur: 'Magnus',
  doombringer: 'Doom', obsidian_destroyer: 'Outworld Destroyer', queenofpain: 'Queen of Pain',
  wisp: 'Io', life_stealer: 'Lifestealer', antimage: 'Anti-Mage', necrolyte: 'Necrophos',
};
export function displayName(name: string | null | undefined): string {
  if (!name) return '—';
  const slug = name.replace(/^npc_dota_(hero_)?|^item_/g, '');
  return aliases[slug] ?? slug.split('_').filter(Boolean).map(part => part[0].toUpperCase() + part.slice(1)).join(' ');
}

export function actionName(action: string | null, hero: string | null): string {
  if (!action) return '—';
  const name = action.replace(/^CDOTA_(?:Ability|Item)_/i, '').replace(/([a-z0-9])([A-Z])/g, '$1_$2');
  const heroParts = hero?.replace(/^npc_dota_hero_/, '').split('_').filter(part => /^[a-z0-9]+$/i.test(part));
  const prefix = heroParts?.length ? new RegExp(`^${heroParts.join('_?')}_`, 'i') : null;
  return displayName(prefix ? name.replace(prefix, '') : name);
}

export function episodeName(kind: string): string {
  return kind === 'reincarnation' ? 'Воскрешение' : 'Смерть';
}

export const numbers = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 0 });
