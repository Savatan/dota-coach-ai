export const transitionKey = 'dotacoach-route-v1';
const pages = ['/', '/upload', '/inspector'];
const pathname = (url: URL) => url.pathname.replace(/\/$/, '') || '/';

export function transitionKind(source: URL, target: URL) {
  const from = pathname(source);
  const to = pathname(target);
  if (source.origin !== target.origin || from === to || !pages.includes(from) || !pages.includes(to)) return null;
  return from === '/' || to === '/' ? 'ink' : 'quick';
}

export function reverseTransition(source: URL, target: URL) {
  return pages.indexOf(pathname(source)) > pages.indexOf(pathname(target));
}

function motionEnabled() {
  return document.documentElement.dataset.effects !== 'low' && !matchMedia('(prefers-reduced-motion: reduce)').matches;
}

function resetCurtain() {
  const root = document.documentElement;
  delete root.dataset.routeIn;
  delete root.dataset.routeOut;
  delete root.dataset.routeReady;
  delete root.dataset.reverse;
}

// Wait for the actual CSS animation, with a bound for throttled or hidden tabs.
function onCurtainEnd(name: string, callback: () => void) {
  const root = document.documentElement;
  const timer = window.setTimeout(complete, 550);
  function cancel() {
    window.clearTimeout(timer);
    root.removeEventListener('animationend', end);
  }
  function complete() {
    cancel();
    callback();
  }
  function end(event: AnimationEvent) {
    if (event.target === root && event.animationName === name) complete();
  }
  root.addEventListener('animationend', end);
  return cancel;
}

let cancelDeparture: (() => void) | undefined;

function prepareNavigation(target: URL) {
  const root = document.documentElement;
  const source = new URL(location.href);
  const kind = transitionKind(source, target);
  if (!kind || !motionEnabled()) return false;
  if (cancelDeparture) return true;
  const reverse = reverseTransition(source, target);
  try {
    const route = { href: target.href, kind, reverse, expire: Date.now() + 15000 };
    sessionStorage.setItem(transitionKey, JSON.stringify(route));
  } catch { return false; }
  resetCurtain();
  root.toggleAttribute('data-reverse', reverse);
  root.dataset.routeOut = kind;
  cancelDeparture = onCurtainEnd('dc-cover', () => {
    const fallback = window.setTimeout(clearDeparture, 2500);
    cancelDeparture = () => window.clearTimeout(fallback);
    location.assign(target.href);
  });
  return true;
}

function clearDeparture() {
  cancelDeparture?.();
  cancelDeparture = undefined;
  resetCurtain();
}

export function navigateTo(href: string) {
  const target = new URL(href, location.href);
  if (!prepareNavigation(target)) location.assign(target.href);
}

export function finishNavigation() {
  const root = document.documentElement;
  if (!root.dataset.routeIn) return;
  let cancelReveal: (() => void) | undefined;
  const frame = requestAnimationFrame(() => {
    if (!root.dataset.routeIn) return;
    root.dataset.routeReady = 'true';
    cancelReveal = onCurtainEnd('dc-uncover', () => {
      if (root.dataset.routeIn) resetCurtain();
    });
  });
  return () => {
    cancelAnimationFrame(frame);
    cancelReveal?.();
  };
}

export function listenForNavigation() {
  const root = document.documentElement;
  function click(event: MouseEvent) {
    if (event.defaultPrevented || event.button || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    const anchor = (event.target as Element | null)?.closest<HTMLAnchorElement>('a[href]');
    if (!anchor || anchor.hasAttribute('download') || (anchor.target && anchor.target !== '_self')) return;
    const target = new URL(anchor.href);
    // A link to the current section must keep the active match and player.
    if (target.origin === location.origin && pathname(target) === pathname(new URL(location.href)) &&
        !target.search && !target.hash && pages.includes(pathname(target))) {
      event.preventDefault();
      document.getElementById('top')?.scrollIntoView();
      return;
    }
    if (prepareNavigation(target)) event.preventDefault();
  }
  function restore(event: PageTransitionEvent) {
    const navigation = performance.getEntriesByType('navigation')[0] as PerformanceNavigationTiming | undefined;
    if (!event.persisted && navigation?.type !== 'back_forward') return;
    clearDeparture();
    if (motionEnabled()) {
      root.dataset.history = 'true';
      window.setTimeout(() => { delete root.dataset.history; }, 320);
    }
  }
  document.addEventListener('click', click);
  window.addEventListener('pagehide', clearDeparture);
  window.addEventListener('pageshow', restore);
  return () => {
    document.removeEventListener('click', click);
    window.removeEventListener('pagehide', clearDeparture);
    window.removeEventListener('pageshow', restore);
  };
}
