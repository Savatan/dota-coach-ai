import { useRef, useState, type ChangeEvent } from 'react';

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
      <a className="workspace" href={inspector ? '#video-setup' : '/inspector'}><i /> {inspector ? 'Подключить видео' : 'Replay Inspector'}</a>
    </div>
  </header>;
}

export function SiteFooter() {
  return <footer className="site-footer"><div className="shell footer"><span>DOTA<span className="accent">COACH</span> AI</span><a href="#top">К началу ↑</a></div></footer>;
}

export function Landing() {
  const fileInput = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState('');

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
    <main className="landing">
      <section className="landing-hero" aria-labelledby="page-title">
        <div className="embers" aria-hidden="true"><i /><i /><i /><i /><i /></div>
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
        </div>
      </section>

      <section className="shell analysis-chapter paper-chapter" id="analysis" aria-labelledby="analysis-heading">
        <div className="analysis-heading">
          <span className="chapter-index" aria-hidden="true">02.</span>
          <h2 id="analysis-heading">ПОНИМАЙ<br />СВОИ ОШИБКИ</h2>
          <p>Посмотри, что происходило в момент эпизода: где находились герои, какой урон они получили и какие способности применили.</p>
        </div>
        <div className="analysis-scene">
          <div className="ink-shard" aria-hidden="true" />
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
          <dl className="video-notes">
            <div><dt>Оригинальный реплей</dt><dd>Подключи локальный MP4 или WebM и возвращайся к нужному кадру по шкале тиков.</dd></div>
            <div><dt>Три шкалы времени</dt><dd>Игровое время, время реплея и позиция в видео показаны отдельно.</dd></div>
            <div><dt>Голосовой разбор</dt><dd>Объяснения и сравнение альтернативных решений — будущий этап разработки.</dd></div>
          </dl>
        </div>
      </section>

      <section className="shell coach-chapter paper-chapter" id="coach" aria-labelledby="coach-heading">
        <div className="coach-scene"><div className="ink-shard" aria-hidden="true" /><img className="coach-figure chapter-figure" src="/inspector-coach.webp" alt="" loading="lazy" width="800" height="1200" /><div className="red-note coach-red">Позиция определяет, на что смотреть в эпизоде.</div></div>
        <div className="coach-copy">
          <span className="chapter-index" aria-hidden="true">04.</span>
          <h2 id="coach-heading">ТВОЙ ЛИЧНЫЙ<br />ТРЕНЕР</h2>
          <p>Выбери позицию, с которой сыграл матч. Инспектор добавит её в контекст разбора.</p>
          <ol className="position-list">
            {positions.map((position, index) => <li key={position}><a href={`/inspector?role=${index + 1}#inspector`}><span>{String(index + 1).padStart(2, '0')}</span><strong>{position}</strong><i aria-hidden="true">↗</i></a></li>)}
          </ol>
        </div>
      </section>

      <section className="landing-finale" aria-labelledby="final-heading">
        <div className="shell finale-inner"><h2 id="final-heading">ТВОЯ СЛЕДУЮЩАЯ ИГРА<br />НАЧИНАЕТСЯ ЗДЕСЬ</h2><button className="primary-action" type="button" disabled={uploading} onClick={() => fileInput.current?.click()}>{uploading ? 'Разбираем реплей…' : 'Загрузить реплей'} <span aria-hidden="true">↗</span></button>
          {error && <p className="upload-status" role="alert">{error}</p>}
        </div>
      </section>
    </main>
    <SiteFooter />
  </>;
}
