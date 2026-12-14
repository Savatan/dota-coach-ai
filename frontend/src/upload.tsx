import { StrictMode, useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { apiJson } from './api';
import { PageTitle, SiteFooter, SiteHeader } from './site';
import { navigateTo } from './navigation';
import './styles.css';
import './upload.css';

const maxBytes = 512 * 1024 * 1024;

function UploadReplay() {
  const [file, setFile] = useState<File>();
  const [error, setError] = useState('');
  const [pending, setPending] = useState(false);
  const [dragging, setDragging] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const busy = useRef(false);

  useEffect(() => {
    function restore(event: PageTransitionEvent) {
      if (!event.persisted) return;
      setPending(false);
      busy.current = false;
    }
    window.addEventListener('pageshow', restore);
    return () => window.removeEventListener('pageshow', restore);
  }, []);

  function choose(candidate?: File) {
    setDragging(false);
    if (!candidate || busy.current) return;
    setFile(undefined);
    if (!candidate.name.toLowerCase().endsWith('.dem')) {
      setError('Выберите оригинальный реплей Dota 2 с расширением .dem.');
    } else if (candidate.size === 0 || candidate.size > maxBytes) {
      setError('Размер реплея должен быть больше нуля и не превышать 512 МиБ.');
    } else {
      setError('');
      setFile(candidate);
    }
  }

  async function submit() {
    if (!file || busy.current) return;
    busy.current = true;
    setError('');
    setPending(true);
    try {
      const { match_id } = await apiJson<{ match_id?: string }>('/api/import', {
        method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: file,
      });
      if (typeof match_id !== 'string' || !/^\d+$/.test(match_id)) throw new Error('В ответе сервера отсутствует ID матча.');
      navigateTo(`/inspector?match=${encodeURIComponent(match_id)}#inspector`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Не удалось обработать запись.');
      setPending(false);
      busy.current = false;
    }
  }

  return <>
    <SiteHeader page="upload" />
    <main className="upload-page">
      <picture className="upload-visual" aria-hidden="true">
        <source media="(max-width: 680px)" srcSet="/art/rubick-mobile.avif" />
        <img src="/art/rubick.avif" width="600" height="400" alt="" decoding="async" />
      </picture>
      <div className="shell upload-layout">
        <PageTitle index="02" label="Оригинальный реплей Dota 2" />
        <h1>Загрузить <em>реплей.</em></h1>
        <p className="upload-lead">Выбери файл матча из клиента Dota 2. После разбора откроется выбор героя и эпизодов.</p>
        <form className="upload-form" aria-busy={pending} onSubmit={event => { event.preventDefault(); void submit(); }}>
          <div className="drop-area" data-dragging={dragging}
            onDragEnter={event => { if (event.dataTransfer.types.includes('Files') && !busy.current) setDragging(true); }}
            onDragOver={event => { if (event.dataTransfer.types.includes('Files')) event.preventDefault(); }}
            onDragLeave={event => { if (!(event.relatedTarget instanceof Node) || !event.currentTarget.contains(event.relatedTarget)) setDragging(false); }}
            onDrop={event => { event.preventDefault(); choose(event.dataTransfer.files[0]); }}>
            <svg width="31" height="31" viewBox="0 0 32 32" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="M5 19v7h22v-7M16 21V5m-6 6 6-6 6 6"/></svg>
            <strong>{file ? file.name : 'Перетащи файл сюда'}</strong>
            <span>{file ? `${new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 1 }).format(file.size / 1024 ** 2)} МиБ` : 'Файл .dem · до 512 МиБ'}</span>
            <input ref={input} type="file" accept=".dem" hidden disabled={pending} onChange={event => { choose(event.target.files?.[0]); event.target.value = ''; }} />
            <button type="button" className="text-action" disabled={pending} onClick={() => input.current?.click()}>{file ? 'Выбрать другой файл' : 'Выбрать файл'}</button>
          </div>
          {error && <p className="upload-alert" role="alert">{error}</p>}
          {pending && <p className="upload-pending" role="status">Файл передаётся серверу и обрабатывается. После разбора откроется матч.</p>}
          <div className="upload-actions"><button className="primary-action" type="submit" disabled={!file || pending}>{pending ? 'Идёт обработка…' : 'Начать разбор'} <span aria-hidden="true">↗</span></button><a href="/inspector#archive">Открыть архив матчей</a></div>
        </form>
      </div>
      <div className="hero-marginal" aria-hidden="true"><i /><strong>RUBICK</strong><span>THE GRAND MAGUS</span></div>
    </main>
    <SiteFooter />
  </>;
}

createRoot(document.getElementById('root')!).render(<StrictMode><UploadReplay /></StrictMode>);
