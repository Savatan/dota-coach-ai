/// <reference types="vite/client" />
const apiBase = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/+$/, '') ?? '';

export function apiUrl(path: string) {
  return `${apiBase}${path}`;
}

export async function apiJson<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(apiUrl(path), init);
  } catch (error) {
    if (init?.signal?.aborted) throw error;
    throw new Error('Сервер недоступен. Проверьте подключение и повторите попытку.');
  }
  const data = await response.json().catch(() => null);
  if (!response.ok || data == null) {
    throw new Error(typeof data?.detail === 'string' ? data.detail : 'Сервер пока не вернул данные. Повторите попытку.');
  }
  return data as T;
}
