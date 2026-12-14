import { StrictMode, useEffect, useRef, useState, type ImgHTMLAttributes } from 'react';
import { createRoot } from 'react-dom/client';
import { animateLanding } from './landing-motion';
import { PageTitle, SiteFooter, SiteHeader, useEffectsQuality } from './site';
import { SteamArt } from './steam-art';
import './styles.css';
import './landing.css';

const positions = [
  ['Carry', 'Фарм, тайминги и момент входа в бой.', 'juggernaut'],
  ['Mid', 'Темп, перемещения между линиями и реализация преимущества.', 'storm_spirit'],
  ['Offlane', 'Давление на линии и момент начала драки.', 'axe'],
  ['Soft Support', 'Перемещения, помощь на линиях и применение контроля.', 'rubick'],
  ['Hard Support', 'Защита керри, позиционирование и расход ресурсов.', 'crystal_maiden'],
];

function DeferredArt({ src, mobileSrc, ...props }: ImgHTMLAttributes<HTMLImageElement> & { mobileSrc?: string }) {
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
  const art = <img {...props} ref={image} src={loaded ? src : undefined} decoding="async" />;
  return mobileSrc ? <picture>{loaded && <source media="(max-width: 680px)" srcSet={mobileSrc} />}{art}</picture> : art;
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
          <div className="hero-figure-layer"><picture>
            <source type="image/avif" media="(max-width: 680px)" srcSet="/art/axe-mobile.avif" />
            <source type="image/avif" srcSet="/art/axe.avif" />
            <source media="(max-width: 680px)" srcSet="/art/axe-mobile.webp" />
            <img className="hero-figure" src="/art/axe.webp" alt="" width="1440" height="810" fetchPriority="high" />
          </picture></div>
          <div className="hero-far-smoke" />
          <div className="hero-smoke" />
          <canvas className="embers" width="1" height="1" />
        </div>
        <div className="shell landing-stage">
          <div className="hero-copy">
            <PageTitle index="01" label="Персональный тренер Dota 2" />
            <h1 id="page-title"><span>ИГРАЙ</span><br /><em>УМНЕЕ.</em></h1>
            <p className="hero-description">Разбирай свои матчи по эпизодам. Изучай урон, позиции героев и применение способностей.</p>
            <div className="landing-actions">
              <a className="primary-action" href="/upload">Начать разбор <span aria-hidden="true">↗</span></a>
              <a className="text-action" href="/inspector">Replay Inspector <span aria-hidden="true">↗</span></a>
            </div>
          </div>
          <div className="hero-marginal" aria-hidden="true"><i /><strong>MOGUL KHAN</strong><span>AXE · DOTA 2</span></div>
          <div className="hero-chapters"><a href="#analysis"><b>02</b> Ошибки <span>↓</span></a><a href="#video-review"><b>03</b> Эпизоды <span>↓</span></a><a href="#coach"><b>04</b> Позиции <span>↓</span></a></div>
        </div>
      </section>

      <div className="paper-story">
      <div className="ink-spine" aria-hidden="true" />
      <section className="shell analysis-chapter paper-chapter" id="analysis" aria-labelledby="analysis-heading">
        <div className="analysis-heading">
          <div className="chapter-label"><span className="chapter-index" aria-hidden="true">02.</span><span>NEVERMORE<br />ПОЛЕВОЙ РАЗБОР</span></div>
          <h2 id="analysis-heading"><span>ПОНИМАЙ</span><span>СВОИ ОШИБКИ</span></h2>
          <p>Изучай позиционирование, использование способностей и предметов, полученный урон и обстоятельства смерти.</p>
        </div>
        <div className="analysis-scene">
          <DeferredArt className="analysis-figure chapter-figure" src="/art/shadow-fiend.avif" mobileSrc="/art/shadow-fiend-mobile.avif" alt="" width="1100" height="570" />
          <div className="art-credit analysis-credit" aria-hidden="true">NEVERMORE <span>/ DEMON EATER</span></div><section className="field-note analysis-note"><h3>Позиционирование</h3><p>Положение героя по тикам и расстояния до союзников и противников.</p></section>
          <section className="red-note analysis-red"><h3>В моменте</h3><p>Смерти и воскрешения, полученный урон, способности и предметы.</p></section>
        </div>
        <p className="analysis-caption">Данные эпизода уже доступны в инспекторе. Оценка решений и персональные рекомендации запланированы для будущего тренера.</p>
      </section>

      <section className="video-chapter" id="video-review" aria-labelledby="video-heading">
        <DeferredArt className="video-crest" src="/art/storm-spirit.avif" mobileSrc="/art/storm-spirit-mobile.avif" alt="" width="1000" height="563" />
        <div className="shell video-chapter-inner">
          <div className="video-intro">
            <div className="chapter-label"><span className="chapter-index" aria-hidden="true">03.</span><span>REPLAY LAB<br />СОБСТВЕННАЯ ИГРА</span></div>
            <h2 id="video-heading">УЧИСЬ НА<br />СОБСТВЕННОЙ ИГРЕ</h2>
            <p>Просматривай эпизоды, изучай телеметрию и возвращайся к важным моментам матча.</p>
            <a className="primary-action" href="/inspector">Replay Inspector <span aria-hidden="true">↗</span></a>
          </div>
          <div className="video-notes">
            <figure className="inspector-preview">
              <a href="/inspector?match=9138984779#inspector" aria-label="Открыть Replay Inspector"><DeferredArt src="/art/inspector-storm.webp" alt="Replay Inspector. Эпизоды Storm Spirit и шкала тиков матча 9138984779" width="850" height="427" /></a>
              <figcaption><span className="preview-hero"><SteamArt group="heroes" name="storm_spirit" />Storm Spirit · матч 9138984779</span><a href="/inspector#video-setup">Подключить видео ↗</a></figcaption>
            </figure>
            <p>Снимок Replay Inspector показывает реальные эпизоды. Голосовой разбор в разработке.</p>
          </div>
        </div>
      </section>

      <section className="shell coach-chapter paper-chapter" id="coach" aria-labelledby="coach-heading">
        <div className="coach-scene"><DeferredArt className="coach-figure chapter-figure" src="/art/dragon-knight.avif" mobileSrc="/art/dragon-knight-mobile.avif" alt="" width="1050" height="591" /><div className="red-note coach-red">Пять позиций. Разные задачи в одном матче.</div></div>
        <div className="coach-copy">
          <div className="chapter-label"><span className="chapter-index" aria-hidden="true">04.</span><span>DAVION<br />ПЯТЬ ПОЗИЦИЙ</span></div>
          <h2 id="coach-heading"><span>ТВОЙ ПЕРСОНАЛЬНЫЙ</span><span>ПУТЬ К ПОБЕДЕ</span></h2>
          <p>Выбери позицию, с которой сыграл матч. Инспектор добавит её в контекст разбора.</p>
          <ol className="position-list">
            {positions.map(([position, description, hero], index) => <li key={position}><a href={`/inspector?role=${index + 1}#inspector`}><span className="role-number">{String(index + 1).padStart(2, '0')}</span><SteamArt group="heroes" name={hero} /><div><strong>{position}</strong><small>{description}</small></div><i aria-hidden="true">↗</i></a></li>)}
          </ol>
        </div>
      </section>
      </div>

      <section className="landing-finale" aria-labelledby="final-heading">
        <DeferredArt className="finale-figure" src="/art/juggernaut.avif" mobileSrc="/art/juggernaut-mobile.avif" alt="" width="810" height="550" />
        <div className="shell finale-inner"><span className="chapter-index finale-index" aria-hidden="true">05.</span><h2 id="final-heading">ТВОЯ СЛЕДУЮЩАЯ ИГРА<br />НАЧИНАЕТСЯ ЗДЕСЬ</h2><a className="primary-action" href="/upload">Начать разбор <span aria-hidden="true">↗</span></a>
        </div>
      </section>
    </main>
    <SiteFooter />
  </>;
}

createRoot(document.getElementById('root')!).render(<StrictMode><Landing /></StrictMode>);
