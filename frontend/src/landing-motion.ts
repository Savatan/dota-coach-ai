import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';

gsap.registerPlugin(ScrollTrigger);

export function animateLanding(landing: HTMLElement) {
  const media = gsap.matchMedia(landing);
  media.add({ motion: '(prefers-reduced-motion: no-preference)', pointer: '(min-width: 800px) and (hover: hover) and (pointer: fine)' }, context => {
    if (!context.conditions?.motion) return;
    const hero = landing.querySelector<HTMLElement>('.landing-hero')!;
    const art = landing.querySelector<HTMLElement>('.hero-art')!;
    const figure = landing.querySelector<HTMLImageElement>('.hero-figure')!;
    const background = landing.querySelector<HTMLElement>('.hero-background')!;
    const reset: (() => void)[] = [];

    if (window.scrollY < 10 && !location.hash && beginIntro()) {
      const intro = gsap.timeline({ defaults: { ease: 'power2.out' } });
      intro.set('.hero-intro', { display: 'grid' })
        .from('.hero-intro i', { scaleX: 0, duration: .34 })
        .from('.hero-intro b', { opacity: 0, duration: .26 }, 0)
        .fromTo('.hero-intro', { clipPath: 'polygon(0 0,100% 0,100% 100%,74% 100%,52% 100%,27% 100%,0 100%)' }, {
          clipPath: 'polygon(0 0,100% 0,100% 0,74% 0,52% 0,27% 0,0 0)', duration: .53, ease: 'power3.inOut',
        }, .29)
        .from('.hero-copy > :nth-child(-n+4)', { y: 15, opacity: .6, duration: .34, stagger: .045 }, .56)
        .from('.hero-rule', { scaleX: 0, duration: .4 }, .64)
        .set('.hero-intro', { display: 'none' }, .83);
      const finish = () => intro.progress(1);
      landing.addEventListener('focusin', finish, { once: true });
      reset.push(() => landing.removeEventListener('focusin', finish));
    }

    gsap.to(background, { scale: 1.14, yPercent: 9, ease: 'none', scrollTrigger: { trigger: hero, start: 'top top', end: 'bottom top', scrub: true } });
    gsap.to('.hero-figure-layer', { yPercent: 13, ease: 'none', scrollTrigger: { trigger: hero, start: 'top top', end: 'bottom top', scrub: true } });

    if (context.conditions.pointer) {
      const figureX = gsap.quickTo(figure, 'x', { duration: .66, ease: 'power2.out' });
      const figureY = gsap.quickTo(figure, 'y', { duration: .66, ease: 'power2.out' });
      const smokeX = gsap.quickTo('.hero-far-smoke', 'x', { duration: .95, ease: 'power2.out' });
      const move = (event: PointerEvent) => {
        const bounds = hero.getBoundingClientRect();
        const x = (event.clientX - bounds.left) / bounds.width - .5;
        const y = (event.clientY - bounds.top) / bounds.height - .5;
        figureX(x * 29);
        figureY(y * 16);
        smokeX(x * -35);
      };
      const leave = () => { figureX(0); figureY(0); smokeX(0); };
      hero.addEventListener('pointermove', move, { passive: true });
      hero.addEventListener('pointerleave', leave);
      reset.push(() => { hero.removeEventListener('pointermove', move); hero.removeEventListener('pointerleave', leave); });
    }

    gsap.timeline({ scrollTrigger: { trigger: '.analysis-scene', start: 'top 88%', once: true } })
      .from('.analysis-figure', { y: 29, opacity: .18, duration: .7, ease: 'power2.out' })
      .from('.analysis-heading .chapter-index', { x: -18, duration: .44 }, .12)
      .from('.analysis-red', { x: -24, duration: .52 }, .18)
      .from('.analysis-note', { y: 24, duration: .58 }, .24);

    gsap.timeline({ scrollTrigger: { trigger: '.video-chapter', start: 'top 82%', once: true } })
      .from('.video-intro h2', { clipPath: 'inset(0 0 90% 0)', y: 13, duration: .55 })
      .from('.video-notes', { x: 20, opacity: .5, duration: .43 }, .15);

    gsap.from('.coach-figure', { clipPath: 'inset(15% 0 45% 0)', y: 27, ease: 'none', scrollTrigger: { trigger: '.coach-scene', start: 'top bottom', end: 'center 68%', scrub: true } });
    gsap.from('.coach-red', { y: 25, ease: 'none', scrollTrigger: { trigger: '.coach-scene', start: 'top bottom', end: 'center 64%', scrub: true } });
    gsap.from('.position-portrait', { opacity: .35, duration: .22, stagger: .07, scrollTrigger: { trigger: '.position-list', start: 'top 89%', once: true } });
    gsap.from('.finale-figure', { x: 42, opacity: .2, ease: 'none', scrollTrigger: { trigger: '.landing-finale', start: 'top bottom', end: 'center 72%', scrub: true } });

    reset.push(emberField(art.querySelector('canvas')!, context.conditions.pointer ? 22 : 9));
    return () => { for (const cleanup of reset) cleanup(); };
  });
  return () => media.revert();
}

function beginIntro() {
  try {
    if (sessionStorage.getItem('dotacoach-intro')) return false;
    sessionStorage.setItem('dotacoach-intro', '1');
    return true;
  } catch {
    return false;
  }
}

function emberField(canvas: HTMLCanvasElement, count: number) {
  const ctx = canvas.getContext('2d');
  if (!ctx) return () => {};
  const sparks = Array.from({ length: count }, () => ({ x: .43 + Math.random() * .54, phase: Math.random(), speed: .04 + Math.random() * .09, length: 1 + Math.random() * 5 }));
  const scale = Math.min(devicePixelRatio, 1.25);
  let visible = false;
  let frame = 0;
  let previous = 0;
  let elapsed = 0;

  function draw(now: number) {
    if (previous) elapsed += Math.min(now - previous, 70) / 1000;
    previous = now;
    ctx!.clearRect(0, 0, canvas.width, canvas.height);
    ctx!.fillStyle = '#d17b56';
    for (const spark of sparks) {
      const age = (spark.phase + elapsed * spark.speed) % 1;
      ctx!.globalAlpha = Math.sin(age * Math.PI) * .52;
      ctx!.fillRect((spark.x + age * .045) * canvas.width, (.87 - age * .6) * canvas.height, scale * spark.length, scale);
    }
    frame = requestAnimationFrame(draw);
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
    canvas.width = Math.round(entry.contentRect.width * scale);
    canvas.height = Math.round(entry.contentRect.height * scale);
  });
  resize.observe(canvas);
  document.addEventListener('visibilitychange', update);
  return () => {
    intersection.disconnect();
    resize.disconnect();
    document.removeEventListener('visibilitychange', update);
    cancelAnimationFrame(frame);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
  };
}
