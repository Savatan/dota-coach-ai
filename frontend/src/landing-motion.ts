import type { Quality } from './site';

export function animateLanding(landing: HTMLElement, quality: Quality) {
  if (!('IntersectionObserver' in window) || !('ResizeObserver' in window)) return;
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const pointer = matchMedia('(min-width: 800px) and (hover: hover) and (pointer: fine)');
  const chapterObserver = new IntersectionObserver(entries => {
    for (const { target, isIntersecting } of entries) {
      if (!isIntersecting) continue;
      (target as HTMLElement).dataset.ready = 'true';
      chapterObserver.unobserve(target);
    }
  }, { threshold: .12 });
  landing.querySelectorAll('.paper-chapter, .video-chapter, .landing-finale').forEach(section => {
    if (!(section as HTMLElement).dataset.ready) chapterObserver.observe(section);
  });

  if (quality !== 'low' && !reduced.matches && !location.hash && scrollY < 10) startIntro(landing, quality);

  let stopHero: (() => void) | undefined;
  function configure() {
    stopHero?.();
    stopHero = quality !== 'low' && !reduced.matches ? heroAtmosphere(landing, quality, pointer.matches) : undefined;
  }
  configure();
  reduced.addEventListener('change', configure);
  pointer.addEventListener('change', configure);
  return () => {
    chapterObserver.disconnect();
    stopHero?.();
    reduced.removeEventListener('change', configure);
    pointer.removeEventListener('change', configure);
  };
}

function startIntro(landing: HTMLElement, quality: Quality) {
  const key = 'dotacoach-motion-intro-v2';
  try {
    if (sessionStorage.getItem(key)) return;
    sessionStorage.setItem(key, '1');
    landing.dataset.intro = quality;
  } catch { /* a storage restriction skips the one-time entrance */ }
}

function heroAtmosphere(landing: HTMLElement, quality: Quality, finePointer: boolean) {
  const hero = landing.querySelector<HTMLElement>('.landing-hero')!;
  const art = landing.querySelector<HTMLElement>('.hero-art')!;
  const canvas = art.querySelector('canvas')!;
  const count = finePointer ? (quality === 'high' ? 26 : 15)
    : matchMedia('(min-width: 681px)').matches ? (quality === 'high' ? 16 : 10) : (quality === 'high' ? 6 : 0);
  if (!count) return () => {};
  const ctx = canvas.getContext('2d');
  if (!ctx) return () => {};
  const sparks = Array.from({ length: count }, () => ({
    x: .08 + Math.random() * .83, phase: Math.random(), speed: .04 + Math.random() * .08, length: 1 + Math.random() * 4,
  }));
  const strength = quality === 'high' ? 22 : 10;
  let visible = false;
  let frame = 0;
  let previous = 0;
  let elapsed = 0;
  let pointerPosition: [number, number] | undefined;
  let heroBounds: DOMRect | undefined;
  let pageTop = 0;

  function draw(now: number) {
    if (pointerPosition) {
      art.style.setProperty('--pointer-x', pointerPosition[0] + 'px');
      art.style.setProperty('--pointer-y', pointerPosition[1] + 'px');
      pointerPosition = undefined;
    }
    const dt = now - previous;
    if (dt >= 31) {
      if (previous) elapsed += Math.min(dt, 70) / 1000;
      previous = now;
      ctx!.clearRect(0, 0, canvas.width, canvas.height);
      ctx!.fillStyle = '#d17b56';
      for (const spark of sparks) {
        const age = (spark.phase + elapsed * spark.speed) % 1;
        ctx!.globalAlpha = Math.sin(age * Math.PI) * .54;
        ctx!.fillRect((spark.x + age * .035) * canvas.width, (.97 - age * .92) * canvas.height, spark.length, 1);
      }
    }
    frame = requestAnimationFrame(draw);
  }

  function bounds() {
    heroBounds = hero.getBoundingClientRect();
    pageTop = heroBounds.top + scrollY;
  }

  const move = (event: PointerEvent) => {
    if (!heroBounds) return;
    pointerPosition = [
      ((event.clientX - heroBounds.left) / heroBounds.width - .5) * strength,
      ((event.clientY + scrollY - pageTop) / heroBounds.height - .5) * strength * .55,
    ];
  };
  const leave = () => { pointerPosition = [0, 0]; };

  if (finePointer) {
    hero.addEventListener('pointerenter', bounds);
    hero.addEventListener('pointermove', move, { passive: true });
    hero.addEventListener('pointerleave', leave);
  }
  function update() {
    if (visible && !document.hidden) {
      if (!frame) frame = requestAnimationFrame(draw);
    } else {
      cancelAnimationFrame(frame);
      frame = previous = 0;
    }
  }

  const intersection = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; update(); });
  intersection.observe(canvas);
  const resize = new ResizeObserver(([entry]) => {
    const { width, height } = entry.contentRect;
    const scale = Math.min(1, 680 / width, 310 / height);
    canvas.width = Math.round(width * scale);
    canvas.height = Math.round(height * scale);
    if (finePointer) bounds();
  });
  resize.observe(canvas);
  document.addEventListener('visibilitychange', update);
  window.addEventListener('pagehide', suspend);
  window.addEventListener('pageshow', update);
  function suspend() {
    cancelAnimationFrame(frame);
    frame = previous = 0;
  }
  return () => {
    intersection.disconnect();
    resize.disconnect();
    document.removeEventListener('visibilitychange', update);
    window.removeEventListener('pagehide', suspend);
    window.removeEventListener('pageshow', update);
    hero.removeEventListener('pointerenter', bounds);
    hero.removeEventListener('pointermove', move);
    hero.removeEventListener('pointerleave', leave);
    suspend();
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    canvas.width = canvas.height = 1;
    art.style.removeProperty('--pointer-x');
    art.style.removeProperty('--pointer-y');
  };
}
