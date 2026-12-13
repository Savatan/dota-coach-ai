export type Match = { match_id: string; game_build?: number; last_tick?: number };
export type MatchDetail = Match & { preferred_player_id: number | null; tick_interval_seconds?: number | null };
export type Player = { player_id: number | null; name: string | null; hero: string | null; team: number | null };
export type SelectablePlayer = Player & { player_id: number };
export type EpisodeSummary = {
  id: string; tick: number; game_time_seconds: number | null; kind: string; attacker_unit: string | null;
};
export type Actor = { player_id: number | null; unit: string | null };
export type CombatEvent = {
  tick: number; time_seconds: number | null; kind: string; source: Actor | null; target: Actor | null;
  name: string | null; damage_amount: number | null; damage_source: string | null;
};
export type Frame = {
  tick: number; replay_time_seconds: number | null;
  hero: { health: number | null; max_health: number | null; mana: number | null; level: number | null; life_state: string | null } | null;
  others: { player_id: number; hero: string | null; relation: 'ally' | 'enemy' | null; distance: number | null }[];
};
type SyncPoint = { tick: number; video_seconds: number };
export type Clip = {
  id: string; url: string; match_id: string; player_id: number; start_tick: number; end_tick: number;
  start_game_time_seconds: number | null; duration_seconds: number; sync_points: SyncPoint[];
};
export type Episode = EpisodeSummary & {
  player_id: number; start_tick: number | null; end_tick: number | null; replay_time_seconds: number | null;
  frames: Frame[]; events: CombatEvent[]; video: Clip | null; has_event_telemetry: boolean;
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

export function episodeName(kind: string): string {
  return kind === 'reincarnation' ? 'Воскрешение' : 'Смерть';
}

export const numbers = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 0 });
