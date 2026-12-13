import { key, session } from './common';
let token = session.get();
export const setToken = (x) => {
  token = x;
  session.set(x);
};
export const hasToken = () => !!token;
export class Notice extends Error {
  constructor(message, status = 0, code = '', fields = [], trace = '') {
    super(message);
    Object.assign(this, { status, code, fields, trace });
  }
}
async function api(path, { method = 'GET', body, tag, requestKey, blob = false, attempts = 1 } = {}) {
  const headers = { Accept: 'application/json' };
  if (token) headers.Authorization = 'Bearer ' + token;
  let data;
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
    data = JSON.stringify(body);
  }
  if (tag) headers['If-Match'] = tag;
  if (method !== 'GET') headers['Idempotency-Key'] = requestKey || key();
  for (let i = 0; ; i++) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 13500);
    try {
      const resp = await fetch('/api/v1/' + path, {
        method,
        headers,
        body: data,
        signal: ctrl.signal,
        cache: 'no-store',
        credentials: 'omit',
        redirect: 'error',
      });
      if (!resp.ok) {
        let e = await resp.json().catch(() => ({}));
        throw new Notice(e.message || 'تعذّر إتمام الطلب.', resp.status, e.code, e.fields, e.trace);
      }
      if (blob) {
        const data = await resp.blob();
        const sha = resp.headers.get('X-Bytes-SHA256');
        if (sha && crypto.subtle) {
          const bytes = await crypto.subtle.digest('SHA-256', await data.arrayBuffer());
          if ([...new Uint8Array(bytes)].map((c) => c.toString(16).padStart(2, '0')).join('') !== sha)
            throw new Notice('ملف غير مطابق للبصمة، أُوقف التنزيل.', 409, 'CORRUPT');
        }
        return data;
      }
      return await resp.json();
    } catch (e) {
      if (i < attempts && (!e.status || e.status === 503)) {
        await new Promise((r) => setTimeout(r, 350));
        continue;
      }
      if (e instanceof Notice) throw e;
      throw new Notice('انقطع الاتصال بالخادم. تحقّق من الشبكة وأعد المحاولة.');
    } finally {
      clearTimeout(timer);
    }
  }
}
export const get = (path) => api(path);
export const send = (path, body, options = {}) => api(path, { method: 'POST', body, ...options });
export const getBlob = (path) => api(path, { blob: true });
