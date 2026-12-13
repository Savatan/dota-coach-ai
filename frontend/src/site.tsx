import { useEffect, useSyncExternalStore } from 'react';
import { listenForNavigation } from './navigation';
import '@fontsource/playfair-display/cyrillic-400.css';
import '@fontsource/playfair-display/latin-400.css';

export const roles = ['Керри', 'Мид', 'Оффлейн', 'Поддержка', 'Полная поддержка'];
const qualities = { high: 'Высокое', balanced: 'Сбалансированное', low: 'Низкое' } as const;
export type Quality = keyof typeof qualities;
const preferenceKey = 'dotacoach-effects';

function readQuality(): Quality {
  try {
    const saved = localStorage.getItem(preferenceKey);
    if (saved === 'high' || saved === 'balanced' || saved === 'low') return saved;
  } catch { /* browser storage can be disabled */ }
  return 'balanced';
}

let quality = readQuality();
document.documentElement.dataset.effects = quality;
const listeners = new Set<() => void>();
function updateQuality(next: Quality) {
  quality = next;
  document.documentElement.dataset.effects = next;
  for (const listener of listeners) listener();
}

function sync(event: StorageEvent) {
  if (event.key === preferenceKey || event.key === null) updateQuality(readQuality());
}

function subscribe(listener: () => void) {
  if (!listeners.size) window.addEventListener('storage', sync);
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
    if (!listeners.size) window.removeEventListener('storage', sync);
  };
}

export function useEffectsQuality() {
  return useSyncExternalStore(subscribe, () => quality);
}

export function SiteHeader({ page }: { page: 'landing' | 'inspector' | 'upload' }) {
  const effects = useEffectsQuality();
  useEffect(listenForNavigation, []);
  useEffect(() => {
    const fragment = location.hash.slice(1);
    if (!fragment || scrollY) return;
    document.getElementById(fragment)?.scrollIntoView({ behavior: 'instant' });
  }, []);

  return <header className="topbar" id="top">
    <div className="shell topbar-inner">
      <a className="brand" href="/" aria-label="DotaCoach AI, главная"><i className="brand-mark" aria-hidden="true">DC</i> <span>DOTA<span>COACH</span> <small>AI</small></span></a>
      <nav aria-label="Навигация">
        {page === 'inspector' ? <><a href="#inspector">Матч</a><a href="#telemetry">Телеметрия</a><a href="#archive">Архив</a></>
          : <><a href="/#analysis">Анализ</a><a href="/#video-review">Видеоразбор</a><a href="/#coach">Позиции</a></>}
      </nav>
      <div className="header-tools">
        <a className="workspace" href={page === 'inspector' ? '#video-setup' : '/inspector'} onClick={page === 'inspector' ? () => document.getElementById('video-setup')?.setAttribute('open', '') : undefined}><i /> {page === 'inspector' ? 'Подключить видео' : <><span className="workspace-desktop">Replay Inspector</span><span className="workspace-mobile">Инспектор</span></>}</a>
        <details className="effect-settings">
          <summary aria-label="Качество эффектов" title="Качество эффектов"><svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="M4 6h16M4 12h16M4 18h16"/><path d="M8 3v6m8 0v6m-5 0v6"/></svg></summary>
          <label><span>Качество эффектов</span><select value={effects} onChange={event => {
            const next = event.target.value as Quality;
            try { localStorage.setItem(preferenceKey, next); } catch { /* retain the choice in this page */ }
            updateQuality(next);
          }}>{Object.entries(qualities).map(([key, title]) => <option value={key} key={key}>{title}</option>)}</select></label>
        </details>
      </div>
    </div>
  </header>;
}

export function SiteFooter() {
  return <footer className="site-footer"><div className="shell footer"><span>DOTA<span className="accent">COACH</span> AI</span><a href="#top">К началу ↑</a></div></footer>;
}
