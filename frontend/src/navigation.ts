export const transitionKey = 'dotacoach-route-v1';

const pages = new Set(['/', '/upload', '/inspector']);
const pathname = (url: URL) => url.pathname.replace(/\/$/, '') || '/';

export function transitionKind(source: URL, target: URL) {
  const from = pathname(source);
  const to = pathname(target);
  if (source.origin !== target.origin || from === to || !pages.has(from) || !pages.has(to)) return null;
  return from === '/' && to === '/upload' ? 'ink' : 'quick';
}

let departureTimer = 0;
function prepareNavigation(target: URL) {
  const root = document.documentElement;
  const kind = transitionKind(new URL(location.href), target);
  if (!kind || root.dataset.effects === 'low' || matchMedia('(prefers-reduced-motion: reduce)').matches) return false;
  window.clearTimeout(departureTimer);
  delete root.dataset.routeOut;
  try {
    sessionStorage.setItem(transitionKey, JSON.stringify({ href: target.href, kind, expire: Date.now() + 15000 }));
  } catch { return false; }
  if (kind === 'quick') return false;
  root.dataset.routeOut = 'ink';
  departureTimer = window.setTimeout(() => location.assign(target), 185);
  return true;
}

export function navigateTo(href: string) {
  const target = new URL(href, location.href);
  if (!prepareNavigation(target)) location.assign(target);
}

export function listenForNavigation() {
  const root = document.documentElement;
  function click(event: MouseEvent) {
    if (event.defaultPrevented || event.button || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    const anchor = (event.target as Element | null)?.closest<HTMLAnchorElement>('a[href]');
    if (!anchor || anchor.hasAttribute('download') || (anchor.target && anchor.target !== '_self')) return;
    if (prepareNavigation(new URL(anchor.href))) event.preventDefault();
  }
  function restore(event: PageTransitionEvent) {
    if (!event.persisted) return;
    delete root.dataset.routeIn;
    delete root.dataset.routeOut;
  }
  document.addEventListener('click', click);
  window.addEventListener('pageshow', restore);
  return () => {
    window.clearTimeout(departureTimer);
    document.removeEventListener('click', click);
    window.removeEventListener('pageshow', restore);
  };
}
