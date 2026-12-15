import { useEffect, useRef, useState } from 'react';
import { apiJson } from './api';

const labels = {
  pending: 'Ожидание запуска',
  opening_replay: 'Поиск демки и запуск Dota 2',
  loading: 'Проверка загрузки реплея',
  selecting_player: 'Проверка камеры игрока',
  seeking: 'Перемотка к эпизоду',
  recording: 'Идёт запись игры',
  processing_video: 'Обработка видео',
  synchronizing: 'Сверка кадров и игровых часов',
  completed: 'Видео готово',
  failed: 'Запись не завершена',
  cancelled: 'Запись отменена',
};
type Job = { id: string; status: keyof typeof labels; message: string };
const headers = { 'X-DotaCoach-Local': '1' };

export function RenderControls({ path, refresh }: { path: string; refresh: () => void }) {
  const key = 'render:' + path;
  const [id, setId] = useState(() => sessionStorage.getItem(key));
  const [job, setJob] = useState<Job>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const completed = useRef(refresh);
  completed.current = refresh;
  const done = job && ['completed', 'failed', 'cancelled'].includes(job.status);

  useEffect(() => {
    if (!id || done) return;
    const controller = new AbortController();
    let timer: number;
    async function poll() {
      try {
        const data = await apiJson<Job>(`/api/render-jobs/${id}`, { headers, signal: controller.signal });
        if (controller.signal.aborted) return;
        setJob(data);
        setError('');
        if (data.status === 'completed') {
          sessionStorage.removeItem(key);
          completed.current();
        } else if (data.status !== 'failed' && data.status !== 'cancelled') {
          timer = window.setTimeout(poll, 1200);
        }
      } catch (e) {
        if (controller.signal.aborted) return;
        setError((e as Error).message);
        timer = window.setTimeout(poll, 4000);
      }
    }
    void poll();
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [id, key, done]);

  async function send(cancel = false) {
    setBusy(true);
    setError('');
    try {
      const url = cancel ? `/api/render-jobs/${id}` : `${path}/render`;
      const data = await apiJson<Job>(url, { method: cancel ? 'DELETE' : 'POST', headers });
      sessionStorage.setItem(key, data.id);
      setJob(data);
      setId(data.id);
      if (data.status === 'completed') {
        sessionStorage.removeItem(key);
        completed.current();
      }
    } catch (e) {
      setError((e as Error).message);
    } finally { setBusy(false); }
  }

  return <div className="render-controls">
    {id && !done
      ? <button className="jump-button" type="button" disabled={busy} onClick={() => send(true)}>Отменить подготовку</button>
      : <button className="jump-button" type="button" disabled={busy} onClick={() => send()}>{done ? 'Повторить подготовку' : 'Подготовить оригинальное видео'}</button>}
    <span role="status">{error || (job ? [labels[job.status], job.message].filter(Boolean).join(' · ') :
      'Локальная запись займёт окно Dota 2. Оставьте его на переднем плане.')}</span>
  </div>;
}
