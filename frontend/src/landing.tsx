import { useEffect, useRef, useState, type ChangeEvent } from 'react';

export const roles = ['Керри', 'Мид', 'Оффлейн', 'Поддержка', 'Полная поддержка'];

const positions = ['Carry', 'Mid', 'Offlane', 'Soft Support', 'Hard Support'];

export function SiteHeader({ inspector = false }: { inspector?: boolean }) {
  return <header className="topbar" id="top">
    <div className="shell topbar-inner">
      <a className="brand" href="/" aria-label="DotaCoach AI, главная"><i className="brand-mark" aria-hidden="true">DC</i> <span>DOTA<span>COACH</span> <small>AI</small></span></a>
      <nav aria-label="Навигация">
        {inspector ? <><a href="#inspector" aria-current="page">Матч</a><a href="#telemetry">Телеметрия</a><a href="#archive">Архив</a></>
          : <><a href="#analysis">Анализ</a><a href="#video-review">Видеоразбор</a><a href="#coach">Позиции</a></>}
      </nav>
      <a className="workspace" href={inspector ? '#video-setup' : '/inspector'}><i /> {inspector ? 'Подключить видео' : <><span className="workspace-desktop">Replay Inspector</span><span className="workspace-mobile">Инспектор</span></>}</a>
    </div>
  </header>;
}

export function SiteFooter() {
  return <footer className="site-footer"><div className="shell footer"><span>DOTA<span className="accent">COACH</span> AI</span><a href="#top">К началу ↑</a></div></footer>;
}

export function Landing() {
  const landing = useRef<HTMLElement>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    let stop: (() => void) | undefined;
    void import('./landing-motion').then(({ animateLanding }) => {
      if (active && landing.current) stop = animateLanding(landing.current);
    }).catch(error => console.warn('Не удалось запустить анимации главной страницы.', error));
    return () => { active = false; stop?.(); };
  }, []);

  async function importReplay(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file || uploading) return;
    setError('');
    if (!file.name.toLowerCase().endsWith('.dem')) {
      setError('Выберите оригинальную запись Dota 2 с расширением .dem.');
      return;
    }
    if (file.size > 512 * 1024 * 1024) {
      setError('Размер демки превышает 512 МиБ.');
      return;
    }
    setUploading(true);
    try {
      const response = await fetch('/api/import', { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: file });
      const body = await response.json();
      if (!response.ok || typeof body.match_id !== 'string') {
        setError(typeof body.detail === 'string' ? body.detail : 'Не удалось обработать запись.');
        return;
      }
      window.location.assign(`/inspector?match=${encodeURIComponent(body.match_id)}`);
    } catch {
      setError('Нет связи с локальным сервером. Проверьте запуск DotaCoach AI.');
    } finally {
      setUploading(false);
    }
  }

  return <>
    <SiteHeader />
    <input ref={fileInput} type="file" accept=".dem" hidden onChange={importReplay} />
    <main className="landing" ref={landing}>
      <section className="landing-hero" aria-labelledby="page-title">
        <div className="hero-art" aria-hidden="true">
          <div className="hero-background" />
          <div className="hero-far-smoke" />
          <div className="hero-figure-layer"><picture><source media="(max-width: 680px)" srcSet="/warlord-mobile.webp" /><img className="hero-figure" src="/warlord.webp" alt="" width="1100" height="1100" fetchPriority="high" /></picture></div>
          <div className="hero-smoke" />
          <canvas className="embers" />
        </div>
        <div className="hero-intro" aria-hidden="true"><i /><b>DC</b><i /></div>
        <div className="shell landing-stage">
          <div className="hero-copy">
            <div className="chapter-index hero-index" aria-hidden="true">01<span>+</span></div>
            <h1 id="page-title">DOTA COACH AI</h1>
            <p className="hero-subtitle">Каждая ошибка — возможность стать сильнее</p>
            <p className="hero-description">Персональный интеллектуальный тренер, который анализирует твои матчи, разбирает игровые решения и помогает совершенствовать навыки.</p>
            <div className="landing-actions">
              <button type="button" className="primary-action" disabled={uploading} onClick={() => fileInput.current?.click()}>{uploading ? 'Разбираем демку…' : 'Загрузить демку'} <span aria-hidden="true">↗</span></button>
              <a className="text-action" href="#analysis">Посмотреть, как это работает <span aria-hidden="true">↓</span></a>
            </div>
            {uploading && <p className="upload-status" role="status">Запись обрабатывается локально. После разбора откроется инспектор матча.</p>}
            {error && <p className="upload-status" role="alert">{error}</p>}
          </div>
          <span className="hero-rule" aria-hidden="true" />
        </div>
      </section>

      <div className="paper-story">
      <div className="ink-spine" aria-hidden="true" />
      <section className="shell analysis-chapter paper-chapter" id="analysis" aria-labelledby="analysis-heading">
        <div className="analysis-heading">
          <span className="chapter-index" aria-hidden="true">02.</span>
          <h2 id="analysis-heading">ПОНИМАЙ<br />СВОИ ОШИБКИ</h2>
          <p>Посмотри, что происходило в момент эпизода: где находились герои, какой урон они получили и какие способности применили.</p>
        </div>
        <div className="analysis-scene">
          <img className="analysis-figure chapter-figure" src="/inspector-analysis.webp" alt="" loading="lazy" width="800" height="1200" />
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
            <p>Открой эпизод в инспекторе и сопоставь видео из клиента Dota 2 с событиями матча по тикам.</p>
            <a className="primary-action" href="/inspector">Открыть Replay Inspector <span aria-hidden="true">↗</span></a>
          </div>
          <div className="video-notes">
            <a className="video-link" href="/inspector#video-setup"><svg viewBox="0 0 32 32" aria-hidden="true"><rect x="3" y="7" width="26" height="18" rx="1"/><path d="m14 12 6 4-6 4z"/></svg><strong>Оригинальное видео Dota 2</strong><span>Как подключить свою запись ↗</span></a>
            <p>Пауза, переход к событию и повтор доступны с привязанным видео. Голосовой разбор и разбор альтернатив в разработке.</p>
          </div>
        </div>
      </section>

      <section className="shell coach-chapter paper-chapter" id="coach" aria-labelledby="coach-heading">
        <div className="coach-scene"><img className="coach-figure chapter-figure" src="/inspector-coach.webp" alt="" loading="lazy" width="800" height="1200" /><div className="red-note coach-red">Позиция определяет, на что смотреть в эпизоде.</div></div>
        <div className="coach-copy">
          <span className="chapter-index" aria-hidden="true">04.</span>
          <h2 id="coach-heading">ТВОЙ ЛИЧНЫЙ<br />ТРЕНЕР</h2>
          <p>Выбери позицию, с которой сыграл матч. Инспектор добавит её в контекст разбора.</p>
          <ol className="position-list">
            {positions.map((position, index) => <li key={position}><a href={`/inspector?role=${index + 1}#inspector`}><span>{String(index + 1).padStart(2, '0')}</span><div className="position-portrait" aria-hidden="true" /><strong>{position}</strong><i aria-hidden="true">↗</i></a></li>)}
          </ol>
        </div>
      </section>
      </div>

      <section className="landing-finale" aria-labelledby="final-heading">
        <img className="finale-figure" src="/sentinel.webp" alt="" loading="lazy" width="900" height="1125" />
        <div className="shell finale-inner"><h2 id="final-heading">ТВОЯ СЛЕДУЮЩАЯ ИГРА<br />НАЧИНАЕТСЯ ЗДЕСЬ</h2><button className="primary-action" type="button" disabled={uploading} onClick={() => fileInput.current?.click()}>{uploading ? 'Разбираем реплей…' : 'Загрузить реплей'} <span aria-hidden="true">↗</span></button>
          {uploading && <p className="upload-status" role="status">Реплей обрабатывается локально.</p>}
          {error && <p className="upload-status" role="alert">{error}</p>}
        </div>
      </section>
    </main>
    <SiteFooter />
  </>;
}
