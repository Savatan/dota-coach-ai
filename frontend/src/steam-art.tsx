import { useState } from 'react';

const steam = 'https://cdn.cloudflare.steamstatic.com/apps/dota2/images/dota_react';
type Group = 'heroes' | 'abilities' | 'items';

function safeKey(value: string) {
  return /^[a-z0-9_]{1,90}$/.test(value) ? value : null;
}

export function heroArt(name: string | null | undefined) {
  return name ? safeKey(name.replace(/^npc_dota_hero_/, '')) : null;
}

export function eventArt(kind: string, name: string | null) {
  if (!name) return null;
  if (kind.startsWith('item_')) return { group: 'items' as const, name: safeKey(name.replace(/^item_/, '')) };
  if (kind.startsWith('ability_')) return { group: 'abilities' as const, name: safeKey(name) };
  return null;
}

const actionAliases: Record<string, string> = { blink_dagger: 'blink', town_portal_scroll: 'tpscroll', teleport_scroll: 'tpscroll' };

export function slotArt(kind: 'ability' | 'item', className: string | null) {
  if (!className) return null;
  const prefix = kind === 'item' ? /^CDOTA_Item_/ : /^CDOTA_Ability_/;
  if (!prefix.test(className)) return null;
  const key = className.replace(prefix, '').replace(/([a-z0-9])([A-Z])/g, '$1_$2').toLowerCase();
  if (kind === 'item') return safeKey(actionAliases[key] ?? key);
  return key.includes('_innate_') ? null : safeKey(key);
}

function SteamPicture({ url, wide }: { url: string; wide: boolean }) {
  const [failed, setFailed] = useState(false);
  if (failed) return null;
  return <img src={url} alt="" width={wide ? 256 : 32} height={wide ? 144 : 32} loading="lazy" decoding="async" referrerPolicy="no-referrer" onError={() => setFailed(true)} />;
}

export function SteamArt({ group, name }: { group: Group; name: string | null }) {
  const url = name && safeKey(name) ? `${steam}/${group}/${name}.png` : null;
  return <span className={group === 'heroes' ? 'steam-portrait' : 'steam-icon'} aria-hidden="true">{url && <SteamPicture key={url} url={url} wide={group === 'heroes'} />}</span>;
}
