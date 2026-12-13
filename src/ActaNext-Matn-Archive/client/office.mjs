// Only same-origin, authenticated office calls. No analytics or remote models.
import { need, key, sha } from '../core/base.mjs';
const slot = 'ax.flow.v1.session';
function set(value) {
  try {
    if (value) sessionStorage.setItem(slot, value);
    else sessionStorage.removeItem(slot);
    return true;
  } catch {
    return false;
  }
}
function get() {
  try {
    return sessionStorage.getItem(slot) || '';
  } catch {
    return '';
  }
}
const id = () =>
  Array.from(crypto.getRandomValues(new Uint8Array(18)), (b) => b.toString(16).padStart(2, '0')).join('');
const item = (card) => 'dossiers/' + card.folder + '/scans/' + card.id;
export class Client {
  device = false;
  canRead = true;
  persist = true;
  allowFiles = false;
  users = [];
  token = '';
  async request(path, method = 'GET', body, tag, bytes = false) {
    const headers = { Accept: bytes ? '*/*' : 'application/json' };
    if (this.token) headers.Authorization = 'Bearer ' + this.token;
    if (body !== undefined) {
      headers['Content-Type'] = 'application/json';
      headers['Idempotency-Key'] = id();
    }
    if (tag) headers['If-Match'] = tag;
    for (let i = 0; i < 2; i++) {
      const controller = new AbortController(),
        timer = setTimeout(() => controller.abort(), 15000);
      try {
        const response = await fetch('/api/v1/' + path, {
          method,
          headers,
          body: body !== undefined ? JSON.stringify(body) : undefined,
          signal: controller.signal,
          credentials: 'omit',
          redirect: 'error',
          cache: 'no-store',
          referrerPolicy: 'no-referrer',
        });
        if (!response.ok) {
          const e = await response.json().catch(() => ({}));
          throw Object.assign(new Error(e.message || 'تعذّر إتمام طلب الأرشيف.'), {
            public: true,
            status: response.status,
            code: e.code,
          });
        }
        if (bytes) {
          let b = new Uint8Array(await response.arrayBuffer());
          need(response.headers.get('X-Bytes-SHA256') === sha(b), 'لا تطابق البايتات البصمة.', 'ARC_INTEGRITY');
          return b;
        }
        let r = await response.json();
        if (r.tag) need(response.headers.get('ETag') === r.tag);
        return r;
      } catch (e) {
        if (!i && (!e.public || e.status === 503) && path !== 'session') {
          await new Promise((done) => setTimeout(done, 400));
          continue;
        }
        if (e.public) throw e;
        need(false, 'انقطع الاتصال بالمكتب. حدّث السجل قبل تكرار أي إجراء.', 'ARC_NET');
      } finally {
        clearTimeout(timer);
      }
    }
  }
  async init() {
    const r = await this.request('session');
    need(r.demo, 'هذا الإصدار مخصص للتدريب فقط.');
    this.allowFiles = !!r.allowFiles;
    this.users = r.users.filter((u) => u.duty !== 'reader').map((u) => ({ ...u, id: u.login.split('.')[1] }));
    this.token = get();
    if (this.token) {
      let data = await this.request('workspace');
      this.user = data.user;
      return this.user;
    }
    return this.login('oran.writer');
  }
  async login(login) {
    need(this.users.some((u) => u.login === login));
    if (this.token)
      await this.request('session', 'DELETE').catch((e) => {
        if (e.status !== 401) throw e;
      });
    this.token = '';
    set('');
    this.user = null;
    const r = await this.request('session', 'POST', { login });
    this.token = r.token;
    this.linked = set(r.token);
    const u = this.users.find((u) => u.login === r.login);
    need(u?.login === login);
    this.user = u;
    return u;
  }
  async reload() {}
  async latest() {}
  async board(q) {
    const r = await this.request('archive/search', 'POST', q);
    need(
      r.actor === this.user.id && r.office === this.user.office && r.duty === this.user.duty,
      'أعد الدخول للتحقق من الجلسة.',
      'DENIED',
    );
    return r;
  }
  async open(card) {
    return this.request(item(card));
  }
  async original(card) {
    return this.request(item(card) + '/original', 'GET', undefined, undefined, true);
  }
  async add(folder, body) {
    return this.request('dossiers/' + folder + '/scans', 'POST', body);
  }
  async change(card, op, data) {
    return this.request(item(card) + '/events', 'POST', { op, data }, card.tag);
  }
  leave(folder = '', target = '') {
    need(
      this.user && this.token && this.token === get(),
      'يلزم حفظ الجلسة داخل التبويب لفتح المكتب. افتح المعاينة في صفحة مستقلة.',
    );
    const path =
      target === 'flow' ? 'flow/' + folder : 'file/' + folder + (target === 'cheque' ? '/money' : '/info');
    location.assign('/office#' + (key(folder) ? path : this.user.duty === 'reader' ? 'home' : 'flow'));
  }
}
