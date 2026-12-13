import { StrictMode, useEffect, useRef, useState, type ImgHTMLAttributes } from 'react';
import { createRoot } from 'react-dom/client';
import { animateLanding } from './landing-motion';
import { SiteFooter, SiteHeader, useEffectsQuality } from './site';
import './styles.css';
import './landing.css';

const positions = [
  ['Carry', 'Фарм, тайминги и момент входа в бой.'],
  ['Mid', 'Темп, перемещения между линиями и реализация преимущества.'],
  ['Offlane', 'Давление на линии и момент начала драки.'],
  ['Soft Support', 'Перемещения, помощь на линиях и применение контроля.'],
  ['Hard Support', 'Защита керри, позиционирование и расход ресурсов.'],
];

function DeferredArt({ src, ...props }: ImgHTMLAttributes<HTMLImageElement>) {
  const image = useRef<HTMLImageElement>(null);
  const [loaded, setLoaded] = useState(false);
  useEffect(() => {
    if (!image.current) return;
    if (!('IntersectionObserver' in window)) { setLoaded(true); return; }
    const observer = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) return;
      observer.disconnect();
      setLoaded(true);
    }, { rootMargin: '45px 0px' });
    observer.observe(image.current);
    return () => observer.disconnect();
  }, []);
  return <img {...props} ref={image} src={loaded ? src : undefined} decoding="async" />;
}

function Landing() {
  const landing = useRef<HTMLElement>(null);
  const effects = useEffectsQuality();

  useEffect(() => landing.current ? animateLanding(landing.current, effects) : undefined, [effects]);

  return <>
    <SiteHeader page="landing" />
    <main className="landing" ref={landing}>
      <section className="landing-hero" aria-labelledby="page-title">
        <div className="hero-art" aria-hidden="true">
          <div className="hero-background" />
          <div className="hero-far-smoke" />
          <div className="hero-figure-layer"><picture>
            <source type="image/avif" media="(max-width: 680px)" srcSet="/art/warlord-mobile.avif" />
            <source type="image/avif" srcSet="/art/warlord.avif" />
            <source media="(max-width: 680px)" srcSet="/warlord-mobile.webp" />
            <img className="hero-figure" src="/warlord.webp" alt="" width="1100" height="1100" fetchPriority="high" />
          </picture></div>
          <div className="hero-smoke" />
          <canvas className="embers" width="1" height="1" />
        </div>
        <div className="shell landing-stage">
          <div className="hero-copy">
            <div className="chapter-index hero-index" aria-hidden="true">01<span>+</span></div>
            <h1 id="page-title">DOTA COACH AI</h1>
            <p className="hero-subtitle">Каждая ошибка — возможность стать сильнее</p>
            <p className="hero-description">Интеллектуальный тренер Dota 2 помогает понимать игровые решения и совершенствовать навыки на основе анализа оригинальных реплеев.</p>
            <div className="landing-actions">
              <a className="primary-action" href="/upload">Начать разбор <span aria-hidden="true">↗</span></a>
              <a className="text-action" href="/inspector">Открыть Replay Inspector <span aria-hidden="true">↗</span></a>
              <a className="text-action hero-more" href="#analysis">Узнать больше <span aria-hidden="true">↓</span></a>
            </div>
          </div>
          <span className="hero-rule" aria-hidden="true" />
        </div>
      </section>

      <div className="paper-story">
      <div className="ink-spine" aria-hidden="true" />
      <section className="shell analysis-chapter paper-chapter" id="analysis" aria-labelledby="analysis-heading">
        <div className="analysis-heading">
          <span className="chapter-index" aria-hidden="true">02.</span>
          <h2 id="analysis-heading"><span>ПОНИМАЙ</span><span>СВОИ ОШИБКИ</span></h2>
          <p>Изучай позиционирование, использование способностей и предметов, полученный урон и обстоятельства смерти.</p>
        </div>
        <div className="analysis-scene">
          <DeferredArt className="analysis-figure chapter-figure" src="/art/analysis.avif" alt="" width="680" height="1020" />
          <section className="field-note analysis-note"><h3>Позиционирование</h3><p>Положение героя по тикам и расстояния до союзников и противников.</p></section>
          <section className="red-note analysis-red"><h3>В моменте</h3><p>Смерти и воскрешения, полученный урон, способности и предметы.</p></section>
        </div>
        <p className="analysis-caption">Данные эпизода уже доступны в инспекторе. Оценка решений и персональные рекомендации запланированы для будущего тренера.</p>
      </section>

      <section className="video-chapter" id="video-review" aria-labelledby="video-heading">
        <div className="shell video-chapter-inner">
          <div className="video-intro">
            <span className="chapter-index" aria-hidden="true">03.</span>
            <h2 id="video-heading">УЧИСЬ НА<br />СОБСТВЕННОЙ ИГРЕ</h2>
            <p>Просматривай эпизоды, изучай телеметрию и возвращайся к важным моментам матча.</p>
            <a className="primary-action" href="/inspector">Открыть Replay Inspector <span aria-hidden="true">↗</span></a>
          </div>
          <div className="video-notes">
            <figure className="inspector-preview">
              <a href="/inspector?match=9138984779#inspector" aria-label="Открыть Replay Inspector"><DeferredArt src="/art/inspector-storm.webp" alt="Replay Inspector. Эпизоды Storm Spirit и шкала тиков матча 9138984779" width="850" height="427" /></a>
              <figcaption><span>Storm Spirit · матч 9138984779</span><a href="/inspector#video-setup">Подключить видео ↗</a></figcaption>
            </figure>
            <p>Снимок Replay Inspector показывает реальные эпизоды. Голосовой разбор в разработке.</p>
          </div>
        </div>
      </section>

      <section className="shell coach-chapter paper-chapter" id="coach" aria-labelledby="coach-heading">
        <div className="coach-scene"><DeferredArt className="coach-figure chapter-figure" src="/art/coach.avif" alt="" width="680" height="1020" /><div className="red-note coach-red">Пять позиций. Разные задачи в одном матче.</div></div>
        <div className="coach-copy">
          <span className="chapter-index" aria-hidden="true">04.</span>
          <h2 id="coach-heading">ТВОЙ ПЕРСОНАЛЬНЫЙ ПУТЬ К ПОБЕДЕ</h2>
          <p>Выбери позицию, с которой сыграл матч. Инспектор добавит её в контекст разбора.</p>
          <ol className="position-list">
            {positions.map(([position, description], index) => <li key={position}><a href={`/inspector?role=${index + 1}#inspector`}><span>{String(index + 1).padStart(2, '0')}</span><div><strong>{position}</strong><small>{description}</small></div><i aria-hidden="true">↗</i></a></li>)}
          </ol>
        </div>
      </section>
      </div>

      <section className="landing-finale" aria-labelledby="final-heading">
        <DeferredArt className="finale-figure" src="/art/sentinel.avif" alt="" width="800" height="1000" />
        <div className="shell finale-inner"><span className="chapter-index finale-index" aria-hidden="true">05.</span><h2 id="final-heading">ТВОЯ СЛЕДУЮЩАЯ ИГРА<br />НАЧИНАЕТСЯ ЗДЕСЬ</h2><a className="primary-action" href="/upload">Загрузить реплей <span aria-hidden="true">↗</span></a>
        </div>
      </section>
    </main>
    <SiteFooter />
  </>;
}

createRoot(document.getElementById('root')!).render(<StrictMode><Landing /></StrictMode>);
