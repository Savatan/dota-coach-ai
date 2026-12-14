import { useEffect, useLayoutEffect, useSyncExternalStore } from 'react';
import { finishNavigation, listenForNavigation } from './navigation';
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

function restoreQuality(event: PageTransitionEvent) {
  if (event.persisted) updateQuality(readQuality());
}

function subscribe(listener: () => void) {
  if (!listeners.size) {
    window.addEventListener('storage', sync);
    window.addEventListener('pageshow', restoreQuality);
  }
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
    if (!listeners.size) {
      window.removeEventListener('storage', sync);
      window.removeEventListener('pageshow', restoreQuality);
    }
  };
}

export function useEffectsQuality() {
  return useSyncExternalStore(subscribe, () => quality);
}

export function SiteHeader({ page }: { page: 'landing' | 'inspector' | 'upload' }) {
  const effects = useEffectsQuality();
  useEffect(listenForNavigation, []);
  useLayoutEffect(finishNavigation, []);
  useEffect(() => {
    const fragment = location.hash.slice(1);
    if (!fragment || scrollY || page === 'inspector') return;
    try { document.getElementById(decodeURIComponent(fragment))?.scrollIntoView({ behavior: 'instant' }); } catch { /* malformed fragment */ }
  }, []);

  return <header className="topbar" id="top">
    <div className="shell topbar-inner">
      <a className="brand" href={page === 'landing' ? '#top' : '/'} aria-label="DotaCoach AI, главная"><i className="brand-mark" aria-hidden="true">DC</i> <span>DOTA<span>COACH</span> <small>AI</small></span></a>
      <nav aria-label="Основная навигация" className="route-nav">
        <a href={page === 'landing' ? '#top' : '/'} aria-current={page === 'landing' ? 'page' : undefined}>Главная</a>
        <a href={page === 'upload' ? '#top' : '/upload'} aria-current={page === 'upload' ? 'page' : undefined}>Загрузка</a>
        <a href={page === 'inspector' ? '#top' : '/inspector'} aria-current={page === 'inspector' ? 'page' : undefined}>Инспектор</a>
      </nav>
      <div className="header-tools">
        <a className="archive-link" href={page === 'inspector' ? '#archive' : '/inspector#archive'}>
          <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
            <path d="M3 4h18v5H3zM5 9v11h14V9M9 13h6" />
          </svg>
          Архив матчей
        </a>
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

export function PageTitle({ index, label }: { index: string; label: string }) {
  return <div className="page-kicker"><span aria-hidden="true">{index}<sup>+</sup></span>{label}</div>;
}

export function SiteFooter() {
  return <footer className="site-footer"><div className="shell footer">
    <div><strong>DOTA<span className="accent">COACH</span> AI</strong><small>Проект о понимании игры. Не связан с Valve.</small></div>
    <nav aria-label="Навигация в подвале"><a href="/">Главная</a><a href="/upload">Загрузка</a><a href="/inspector">Инспектор</a></nav>
    <a className="footer-top" href="#top">К началу ↑</a>
  </div></footer>;
}
