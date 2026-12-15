// Art direction for the Inspector, keyed by replay names (including legacy aliases).
// Use light shades that work as text on the dark panel and behind the play icon.
const themes = [
  ['#56e3dc', 'storm_spirit morphling elder_titan muerta oracle tidehunter kunkka'],
  ['#ff7770', 'axe bloodseeker centaur chaos_knight grimstroke lycan mars'],
  ['#ff9461', 'lina dragon_knight ember_spirit huskar batrider clinkz phoenix techies'],
  ['#ff8250', 'nevermore shadow_fiend doom_bringer warlock life_stealer lifestealer juggernaut'],
  ['#ffca65', 'monkey_king legion_commander dawnbreaker bristleback brewmaster sand_king phantom_lancer keeper_of_the_light'],
  ['#ecae7a', 'primal_beast earthshaker sniper beastmaster lone_druid magnataur tusk ursa'],
  ['#bbdf77', 'pudge hoodwink alchemist viper venomancer veno enchantress windrunner treant'],
  ['#93ed74', 'rubick pugna necrolyte undying medusa earth_spirit furion'],
  ['#50e5a0', 'skeleton_king wraith_king underlord abyssal_underlord terrorblade death_prophet necrophos'],
  ['#7dd5ff', 'drow_ranger ancient_apparition crystal_maiden winter_wyvern lich jakiro phantom_assassin mirana'],
  ['#79b3ff', 'naga_siren spirit_breaker luna razor disruptor sven leshrac meepo zeus zuus'],
  ['#9b9bff', 'night_stalker vengefulspirit arc_warden abaddon enigma slardar slark faceless_void'],
  ['#c19aff', 'spectre lion anti_mage antimage void_spirit riki bane witch_doctor invoker dark_seer'],
  ['#ea91ef', 'shadow_demon dazzle bex dark_willow puck templar_assassin silencer'],
  ['#ff8ca7', 'queenofpain queen_of_pain pangolier broodmother snapfire marci ringmaster'],
  ['#bdd3df', 'tiny wisp tinker clockwerk rattletrap gyrocopter shredder']
] as const;

const accents = new Map(themes.flatMap(([color, heroes]) =>
  heroes.split(' ').map(hero => [hero, color] as const)));

export function heroAccent(hero?: string | null): string {
  const key = hero?.toLowerCase().replace(/^npc_dota_hero_/, '');
  if (!key || !/^[a-z0-9_]+$/.test(key)) return '#e5a89e';
  const accent = accents.get(key);
  if (accent) return accent;
  // Keep new heroes consistent across matches, even without a loaded portrait.
  let hash = 0;
  for (const char of key) hash = (Math.imul(hash, 31) + char.charCodeAt(0)) >>> 0;
  return themes[hash % themes.length][0];
}
