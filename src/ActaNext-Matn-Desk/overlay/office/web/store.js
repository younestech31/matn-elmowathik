import { emptyStudio, releaseById, materialize } from '../domain/studio.mjs';
import { checkedRoles, textBlocker } from '../domain/mandates.mjs';
import { defineStore } from 'pinia';
import { nextTick } from 'vue';
import { detach, canChangeIdentity, draft, tools as room } from './link/transfer.js';
import { get, getBlob, send, setToken, hasToken, Notice } from './api';
import {
  clone,
  key,
  download,
  pin,
  snapshot,
  assignSnap,
  optionsFor,
  routes,
  role,
  ar,
  equal,
} from './common';
import {
  assess,
  catalog,
  getTemplate,
  createDoc,
  blankForm,
  shareError,
  reportDiff,
} from '../domain/document.mjs';
let bubble,
  auto,
  pending,
  serial = 0,
  lastAction = null,
  retrySave = null,
  loadIndex = 0,
  workspaceRead = 0,
  fileRead = 0,
  dialogAnswer;
function resetTimer() {
  clearTimeout(auto);
  lastAction = null;
}
const pause = (ms) => new Promise((r) => setTimeout(r, ms));
const safeParam = (x) => (/^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$/.test(x || '') ? x : '');
const tabKeys = ['info', 'edit', 'preview', 'review', 'versions', 'events', 'money'];
export const useDesk = defineStore('office', {
  state: () => ({
    portable: import.meta.env.MODE === 'portable',
    persistent: true,
    loaded: false,
    fatal: '',
    users: [],
    user: null,
    demo: false,
    allowFiles: false,
    team: [],
    files: [],
    events: [],
    reminders: [],
    studio: emptyStudio(),
    designer: null,
    studioTab: 'models',
    now: Date.now(),
    page: 'home',
    tab: 'edit',
    drawer: false,
    search: false,
    popup: '',
    modal: '',
    dialog: null,
    toast: null,
    busy: 0,
    loading: false,
    scope: 0,
    switching: false,
    commandPending: false,
    moneyIntent: null,
    file: null,
    doc: null,
    newFile: null,
    formDirty: false,
    formSaving: false,
    focusField: '',
    focusClause: 'parties',
    side: 'fields',
    sideOpen: false,
    epoch: 0,
    dirty: false,
    saving: false,
    saveError: '',
    conflict: null,
    log: [],
    redo: [],
    previewModel: null,
    wordBusy: '',
    jumpToProof: false,
    switchOffice: 'oran',
    returnPage: '',
    reauth: false,
    loginError: '',
    readiness: null,
  }),
  getters: {
    studioDirty: (s) =>
      !!s.designer && (!s.designer.entry || !equal(s.designer.recipe, s.designer.entry.recipe)),
    studioQueue: (s) => s.studio.items.filter((x) => x.state === 'review'),
    powerQueue() {
      return this.active.filter((f) => f.state === 'draft' && f.pending > 0);
    },
    active: (s) => s.files.filter((x) => !x.archived),
    reviewList() {
      return this.active.filter((f) => f.state === 'review');
    },
    writer: (s) => s.user?.duty === 'writer',
    reviewer: (s) => s.user?.duty === 'reviewer',
    reader: (s) => s.user?.duty === 'reader',
    editable() {
      return this.writer && this.file?.act?.state === 'draft' && !this.file?.archived;
    },
    lockedByMoney: (s) => (id) => !!s.file?.moneyLocked && ['date', 'price'].includes(id),
    canAttach() {
      return this.writer && (!this.file?.act || this.editable) && !this.file?.archived;
    },
    inEditor: (s) => s.page === 'file' && ['edit', 'preview'].includes(s.tab),
    act: (s) => s.file?.act,
    validation() {
      return this.doc
        ? assess(
            this.doc,
            this.file?.proofs.map((p) => p.key) || [],
            this.dirty ? [] : checkedRoles(this.file),
          )
        : { errors: [], notes: [], counts: {}, ready: false };
    },
    textErrors() {
      return this.validation.errors.filter(textBlocker);
    },
    person: (s) => (id) => s.team.find((t) => t.id === id)?.name || 'عضو المكتب',
    path() {
      if (this.page === 'models' && this.designer?.entry)
        return 'models/' + (this.designer.archive ? this.designer.entry.releaseId : this.designer.entry.id);
      if (this.page === 'file' && this.file) return 'file/' + this.file.id + '/' + this.tab;
      return this.page === 'intake' && this.file ? 'intake/' + this.file.id : this.page;
    },
  },
  actions: {
    notify(message, type = 'ok') {
      clearTimeout(bubble);
      this.toast = { message, type };
      bubble = setTimeout(() => (this.toast = null), type === 'error' ? 5900 : 3300);
    },
    error(e) {
      if (e?.status === 401 && this.user) {
        const held = room.stored;
        detach();
        this.search = false;
        this.drawer = false;
        this.popup = '';
        if (this.dialog) this.answer(null);
        this.reauth = true;
        this.modal = 'accounts';
        this.switchOffice = this.user.office;
        this.loginError =
          'انتهت الجلسة. ' +
          (held ? 'أُفرغت خزانة التبويب المؤقتة. ' : '') +
          'أعد الدخول بنفس الحساب للمتابعة.';
      } else this.notify(e?.message || 'تعذّرت العملية.', 'error');
    },
    async task(action) {
      if (this.busy) return;
      this.busy++;
      try {
        return await action();
      } catch (e) {
        this.error(e);
      } finally {
        this.busy--;
      }
    },
    async start() {
      this.fatal = '';
      try {
        const r = await get('session');
        this.users = r.users;
        this.persistent = r.persistent !== false;
        this.demo = r.demo;
        this.allowFiles = r.allowFiles;
        if (hasToken())
          try {
            await this.reload();
          } catch (e) {
            if (e.status === 401) setToken('');
            else throw e;
          }
        if (!this.user && this.demo && this.users.length)
          await this.authenticate(
            this.users.find((v) => v.login === 'oran.writer')?.login || this.users[0].login,
          );
        if (this.user) await this.fromUrl(true);
        this.loaded = true;
      } catch (e) {
        this.fatal = e.message;
        this.loaded = true;
      }
    },
    // Navigation and identity each invalidate late replies independently of server authorization.
    invalidateDocumentRequests() {
      this.scope++;
      fileRead++;
      this.wordBusy = '';
    },
    beginSwitch() {
      detach();
      this.moneyIntent = null;
      this.switching = true;
      this.loading = false;
      loadIndex++;
      workspaceRead++;
      this.invalidateDocumentRequests();
    },
    async reload() {
      if (this.switching) return;
      const ticket = ++workspaceRead;
      try {
        const w = await get('workspace');
        if (ticket === workspaceRead) this.receiveWorkspace(w);
      } catch (e) {
        if (ticket === workspaceRead) throw e;
      }
    },
    receiveWorkspace(w) {
      this.user = w.user;
      this.team = w.team;
      this.studio = w.studio || emptyStudio();
      this.files = w.files.map((f) =>
        f.form.chosen ? { ...f, modelName: releaseById(this.studio, f.form.chosen)?.recipe.name } : f,
      );
      this.events = w.events;
      this.reminders = w.reminders || [];
      this.now = Date.now();
      this.switchOffice = w.user.office;
    },
    async authenticate(login, password = '') {
      const r = await send('session', { login, password });
      setToken(r.token);
      try {
        const w = await get('workspace');
        if (w.user.login !== login.trim().toLowerCase()) throw new Notice('تعذّر تأكيد هوية الحساب.');
        workspaceRead++;
        this.receiveWorkspace(w);
      } catch (e) {
        setToken('');
        throw e;
      }
    },
    openSwitch() {
      this.loginError = '';
      this.switchOffice = this.user.office;
      this.popup = '';
      this.drawer = false;
      this.modal = 'accounts';
    },
    async changeIdentity(login, password) {
      if (this.busy) return;
      if (this.reauth && login !== this.user.login) return;
      this.loginError = '';
      const old = this.user,
        inStudio = this.page === 'models',
        priorItem = this.designer?.entry?.id || '';
      let desired = this.file?.id,
        tab = this.tab;
      if (!this.reauth && !(await this.safeToLeave())) return;
      if (!this.reauth && !(await canChangeIdentity(this))) return;
      if (this.busy || this.switching || (this.reauth && login !== this.user?.login)) return;
      this.beginSwitch();
      this.busy++;
      try {
        if (old && !this.reauth && hasToken() && this.demo) {
          await send('session', undefined, { method: 'DELETE', attempts: 0 }).catch(() => {});
          setToken('');
        }
        await this.authenticate(login, password);
        this.modal = '';
        if (this.reauth) {
          this.reauth = false;
          if (desired && (old?.office !== this.user.office || !this.files.some((f) => f.id === desired))) {
            this.closeFile();
            await this.go('home', '', '', true, true);
            this.notify('لم يعد الملف متاحًا لهذا الحساب. أُغلقت مساحته بعد تجديد الجلسة.', 'info');
            return;
          }
          this.notify('تجدّدت الجلسة. يمكنك متابعة الحفظ.');
          return;
        }
        const file = old?.office === this.user.office && this.files.find((f) => f.id === desired);
        const keepStudio = inStudio && old?.office === this.user.office;
        this.closeFile();
        if (keepStudio) await this.go('models', priorItem, this.studioTab, true, true);
        else
          await this.go(
            file ? 'file' : 'home',
            file?.id,
            file ? (this.reviewer && file.state === 'review' && tab !== 'money' ? 'review' : tab) : '',
            true,
            true,
          );
        this.notify('أنت الآن في ' + this.user.officeLabel + ' · ' + role[this.user.duty]);
      } catch (e) {
        if (!this.reauth && !hasToken()) this.clearWorkspace();
        this.loginError = e.message;
      } finally {
        this.switching = false;
        this.busy--;
      }
    },
    clearWorkspace() {
      detach();
      this.closeFile();
      this.user = null;
      this.files = [];
      this.studio = emptyStudio();
      this.studioTab = 'models';
      this.events = [];
      this.reminders = [];
      this.team = [];
      this.modal = '';
      this.popup = '';
      this.toast = null;
      this.search = false;
      this.page = 'home';
      this.loginError = '';
      this.updateUrl(true);
    },
    async logout() {
      if (this.busy || !(await this.safeToLeave()) || this.switching || !(await canChangeIdentity(this)))
        return;
      this.beginSwitch();
      this.busy++;
      try {
        await send('session', undefined, { method: 'DELETE' });
      } catch {
      } finally {
        setToken('');
        this.clearWorkspace();
        this.switching = false;
        this.busy--;
      }
    },
    async ask({
      title,
      body = '',
      ok = 'متابعة',
      danger = false,
      reason = false,
      label = 'السبب',
      initial = '',
    }) {
      if (dialogAnswer) dialogAnswer(null);
      return new Promise((r) => {
        this.dialog = { title, body, ok, danger, reason, label, text: initial };
        dialogAnswer = r;
      });
    },
    answer(v) {
      const fn = dialogAnswer;
      dialogAnswer = null;
      this.dialog = null;
      fn?.(v);
    },
    async safeToLeave() {
      if (this.formSaving || this.commandPending) return false;
      if (
        this.studioDirty &&
        !(await this.ask({
          title: 'مغادرة محرّر النماذج؟',
          body: 'لم تُحفظ التغييرات بعد. ارجع إلى المحرّر لحفظ المسودة، أو تجاهل ما عدّلته.',
          ok: 'تجاهل ومغادرة',
          danger: true,
        }))
      )
        return false;
      if (this.page === 'intake' && this.formDirty) {
        if (
          !(await this.ask({
            title: 'مغادرة إدخال الملف؟',
            body: 'ستفقد تغييرات هذه الخطوة التي لم تُحفظ. يمكنك اختيار «حفظ ومغادرة» بدلًا من ذلك.',
            ok: 'تجاهل ومغادرة',
            danger: true,
          }))
        )
          return false;
        this.formDirty = false;
      }
      if (this.saving || this.dirty) {
        if (!this.saveError && !this.conflict && (await this.flush())) return true;
        if (this.dirty) {
          if (
            !(await this.ask({
              title: 'ما زالت لديك تعديلات محلية',
              body: 'لم تُكتب هذه التعديلات في سجل الملف. هل تريد تجاهلها؟',
              ok: 'تجاهل التعديلات',
              danger: true,
            }))
          )
            return false;
          this.dirty = false;
          this.conflict = null;
          this.epoch++;
        }
      }
      return true;
    },
    updateUrl(replace = false) {
      let h = '#' + this.path;
      try {
        if (location.hash !== h) history[replace ? 'replaceState' : 'pushState']({}, '', h);
      } catch {}
      document.title = (this.page === 'file' ? this.file?.ref : routes[this.page]) + ' · ActaNext';
    },
    async fromUrl(initial = false) {
      const [page, id, tab] = location.hash.slice(1).split('/');
      if (initial && !this.user) return;
      return this.go(
        initial && !page ? 'finance' : Object.hasOwn(routes, page) ? page : 'home',
        safeParam(id),
        tab,
        true,
        initial,
      );
    },
    async go(page = 'home', id = '', tab = '', replace = false, force = false) {
      if (!force && (this.switching || this.commandPending || this.reauth || room.current)) {
        this.updateUrl(true);
        return false;
      }
      this.popup = '';
      this.drawer = false;
      this.search = false;
      const sameFile = page === 'file' && this.page === 'file' && id && this.file?.id === id;
      if (!force && !sameFile && !(await this.safeToLeave())) {
        this.updateUrl(true);
        return false;
      }
      if (sameFile && tab === 'money' && !(await this.flush())) {
        this.updateUrl(true);
        return false;
      }
      if (this.conflict && sameFile) {
        this.modal = 'conflict';
        return false;
      }
      if (this.reader && page === 'finance') page = 'home';
      if (this.reader && tab === 'money') tab = 'info';
      if (page === 'intake' && !this.writer) page = 'home';
      if (page === 'file' && !id) page = 'files';
      this.modal = '';
      this.sideOpen = false;
      const ticket = ++loadIndex;
      try {
        if (!sameFile) {
          this.loading = true;
          let bundle = null;
          if (id && ['file', 'intake'].includes(page)) bundle = await get('dossiers/' + id);
          if (ticket !== loadIndex) return false;
          if (bundle && page === 'intake' && (bundle.act || bundle.archived)) page = 'file';
          this.closeFile();
          if (bundle) this.applyBundle(bundle);
          if (page === 'intake') {
            const snap = releaseById(this.studio, tab);
            const initial =
              snap?.kind === 'template'
                ? { ...blankForm(snap.recipe.type), chosen: snap.releaseId }
                : blankForm(getTemplate(tab).id);
            this.newFile = clone(bundle?.form || initial);
            this.formDirty = false;
          }
          if (!force && ((this.page === 'file' && page !== 'file') || ['models', 'finance'].includes(page)))
            await this.reload();
          if (ticket !== loadIndex) return false;
          if (page === 'models') {
            this.studioTab =
              ['library', 'log', 'queue'].includes(tab) && (!this.reader || tab === 'library')
                ? tab
                : 'models';
            if (id) {
              const now = this.studio.items.find((x) => x.id === id);
              const entry = now || this.studio.releases.find((x) => x.releaseId === id || x.id === id);
              if (entry)
                this.designer = {
                  entry: clone(entry),
                  recipe: clone(entry.recipe),
                  key: key(),
                  archive: !now,
                };
              else this.notify('المورد غير متاح لهذا الحساب.', 'info');
            }
          }
          if (ticket !== loadIndex) return false;
        }
        this.page = page;
        if (page === 'file')
          this.tab = !this.act
            ? 'info'
            : tab === 'edit' && !this.editable
              ? 'preview'
              : tabKeys.includes(tab)
                ? tab
                : this.reviewer && this.act.state === 'review'
                  ? 'review'
                  : this.editable
                    ? 'edit'
                    : 'preview';
        this.updateUrl(replace);
        await nextTick();
        window.scrollTo(0, 0);
        document.querySelector('.page-main')?.scrollTo(0, 0);
        return true;
      } catch (e) {
        if (ticket !== loadIndex) return false;
        this.error(e);
        if (!this.dirty) {
          this.closeFile();
          this.page = 'home';
          this.updateUrl(true);
        }
        return false;
      } finally {
        if (ticket === loadIndex) this.loading = false;
      }
    },
    async newRecipe(recipe) {
      if (!this.writer || this.busy || this.commandPending) return;
      if (this.studioDirty && !(await this.safeToLeave())) return;
      this.modal = '';
      this.designer = { entry: null, recipe: clone(recipe), key: key(), archive: false };
      this.updateUrl();
      await nextTick();
      window.scrollTo(0, 0);
    },
    open(f, tab = '') {
      return this.go('file', f.id, tab);
    },
    closeFile() {
      this.invalidateDocumentRequests();
      this.previewModel = null;
      this.designer = null;
      resetTimer();
      retrySave = null;
      this.file = null;
      this.newFile = null;
      this.doc = null;
      this.conflict = null;
      this.dirty = this.formDirty = false;
      this.saveError = '';
      this.side = 'fields';
      this.focusField = '';
      this.focusClause = 'parties';
      this.log = [];
      this.redo = [];
      this.readiness = null;
      this.epoch++;
    },
    applyBundle(f) {
      this.file = f;
      this.doc = f.document ? clone(f.document) : null;
      this.focusClause = this.doc?.clauses[0].uid || 'parties';
      this.dirty = false;
      this.saveError = '';
      this.readiness = null;
      retrySave = null;
      this.conflict = null;
      this.epoch++;
    },
    async refresh() {
      if (this.page === 'intake' || this.busy || this.loading) return;
      await this.task(async () => {
        const scope = this.scope;
        if (this.file) {
          if (!(await this.flush()) || scope !== this.scope) return;
          if (!(await this.refreshFile())) return;
        }
        if (scope !== this.scope) return;
        await this.reload();
        if (scope === this.scope) this.notify('حُدِّثت بيانات المكتب');
      });
    },
    async refreshFile() {
      if (!this.file) return false;
      const original = this.file,
        ticket = ++fileRead,
        when = serial;
      let f;
      try {
        f = await get('dossiers/' + original.id);
      } catch (e) {
        if (ticket === fileRead && original === this.file) throw e;
        return false;
      }
      // This read may predate the first keystroke, a later save, a different tab action,
      // or a new office. It must never turn a newer local edit into a "saved" old value.
      if (
        ticket !== fileRead ||
        this.file !== original ||
        serial !== when ||
        this.dirty ||
        this.saving ||
        this.conflict
      )
        return false;
      this.readiness = null;
      if (this.act?.revisionId !== f.act?.revisionId) {
        this.log = [];
        this.redo = [];
        this.applyBundle(f);
      } else this.file = f;
      if (this.page === 'file' && this.tab === 'edit' && !this.editable) {
        this.tab = this.act ? 'preview' : 'info';
        this.updateUrl(true);
      }
      return true;
    },
    async selectTab(tab) {
      await this.go('file', this.file.id, tab);
    },
    previewTemplate(t) {
      const seed = blankForm(t.id);
      let f = this.page === 'intake' ? this.newFile : seed;
      const published = releaseById(this.studio, f.chosen || t.releaseId);
      this.previewModel = published
        ? materialize(published.recipe, f, 'مثال', published)
        : createDoc(
            { ...seed, ...f, type: t.id, sellers: shareError(f.sellers) ? seed.sellers : f.sellers },
            'مثال',
          );
      this.modal = 'template';
    },
    async gotoIssue(e) {
      if (e.type === 'verification') {
        await this.selectTab('info');
        await nextTick();
        document.getElementById('power-' + e.key)?.scrollIntoView({ block: 'center', behavior: 'smooth' });
        return;
      }
      if (e.type === 'proof') {
        await this.selectTab('info');
        await nextTick();
        document.getElementById('proofs')?.scrollIntoView({ behavior: 'smooth' });
        return;
      }
      await this.selectTab('edit');
      await nextTick();
      if (e.key) {
        this.pickField(e.key);
        return;
      }
      if (e.uid) this.jump(e.uid);
      else document.querySelector('.doc-title')?.focus();
    },
    pickField(k) {
      this.focusField = k;
      this.side = 'fields';
      this.sideOpen = true;
      nextTick(() => {
        const el = document.getElementById('f-' + k);
        if (el) {
          el.scrollIntoView({ block: 'nearest' });
          el.focus({ preventScroll: true });
          el.select?.();
        }
      });
    },
    jump(uid) {
      this.focusClause = uid;
      this.sideOpen = false;
      nextTick(() =>
        document.getElementById('clause-' + uid)?.scrollIntoView({ behavior: 'smooth', block: 'center' }),
      );
    },
    mutate(id, callback, combine = true) {
      if (
        !this.editable ||
        this.conflict ||
        !this.doc ||
        this.switching ||
        this.loading ||
        this.commandPending
      )
        return;
      const now = Date.now();
      if (!combine || !lastAction || lastAction.id !== id || now - lastAction.at > 880) {
        this.log.push(snapshot(this.doc));
        if (this.log.length > 48) this.log.shift();
      }
      lastAction = combine ? { id, at: now } : null;
      this.redo = [];
      callback(this.doc);
      this.dirtied();
    },
    dirtied() {
      serial++;
      this.dirty = true;
      this.saveError = '';
      this.readiness = null;
      clearTimeout(auto);
      auto = setTimeout(() => this.flush(), 1650);
    },
    undo(forward = false) {
      const origin = forward ? this.redo : this.log,
        target = forward ? this.log : this.redo;
      if (
        !origin.length ||
        this.conflict ||
        !this.editable ||
        this.switching ||
        this.loading ||
        this.commandPending
      )
        return;
      target.push(snapshot(this.doc));
      assignSnap(this.doc, origin.pop());
      this.epoch++;
      lastAction = null;
      this.dirtied();
    },
    async flush(announce = false) {
      clearTimeout(auto);
      if (this.conflict) {
        this.modal = 'conflict';
        return false;
      }
      if (pending) {
        if (!(await pending)) return false;
      }
      if (!this.dirty) {
        if (announce) this.notify('جميع التغييرات محفوظة');
        return true;
      }
      if (!this.editable) return false;
      if (pending) return pending;
      pending = this.write().finally(() => {
        pending = null;
      });
      const ok = await pending;
      if (ok && this.dirty) return this.flush(announce);
      if (ok && announce) this.notify('تم الحفظ · الإصدار ' + this.act.ordinal);
      return ok;
    },
    async write() {
      if (!retrySave)
        retrySave = {
          id: this.file.id,
          path: 'acts/' + this.act.id + '/document',
          body: clone(this.doc),
          tag: this.act.etag,
          serial,
          requestKey: key(),
        };
      const p = retrySave;
      this.saving = true;
      this.saveError = '';
      try {
        const r = await send(p.path, p.body, { method: 'PUT', tag: p.tag, requestKey: p.requestKey });
        const latest = await get('dossiers/' + p.id);
        if (this.file?.id !== p.id) return false;
        retrySave = null;
        if (latest.act.revisionId !== r.revisionId) {
          if (p.serial !== serial) {
            this.stale(latest);
            return false;
          }
          this.applyBundle(latest);
          this.log = [];
          this.redo = [];
          this.notify('تم حفظ نسختك ثم وصل تعديل آخر. راجع سجل الإصدارات.', 'info');
          return true;
        }
        this.file = latest;
        if (serial === p.serial) {
          this.doc = clone(latest.document);
          this.dirty = false;
          lastAction = null;
        } else {
          this.doc.roles = clone(latest.document.roles);
          this.doc.assets = clone(latest.document.assets);
        }
        return true;
      } catch (e) {
        if (e.status === 412 || e.status === 409) {
          retrySave = null;
          try {
            this.stale(await get('dossiers/' + p.id));
            return false;
          } catch (err) {
            e = err;
          }
        }
        if (e.status && e.status < 500 && e.status !== 401) retrySave = null;
        this.saveError = e.message;
        this.error(e);
        return false;
      } finally {
        this.saving = false;
      }
    },
    stale(remote) {
      resetTimer();
      this.conflict = { remote, choices: optionsFor(this.file.document, this.doc, remote.document) };
      this.modal = 'conflict';
      this.saveError = 'تحتاج التعديلات إلى مقارنة';
    },
    async reconcile(takeRemote = false) {
      const { remote, choices } = this.conflict;
      if (
        takeRemote &&
        !(await this.ask({
          title: 'استعمال إصدار الخادم فقط؟',
          body: 'لن تُحفظ النسخة المحلية. يمكنك تنزيلها أولًا.',
          ok: 'استعمال إصدار الخادم',
          danger: true,
        }))
      )
        return;
      const mine = this.doc;
      this.applyBundle(remote);
      this.redo = [];
      this.log = [];
      this.modal = '';
      if (takeRemote) return;
      this.mutate(
        'merge',
        (d) => {
          for (const c of choices)
            if (c.choice === 'mine') {
              if (c.id === 'title') d.title = mine.title;
              else if (c.id === 'clauses') d.clauses = mine.clauses;
              else d.fields.find((f) => f.id === c.id).value = mine.fields.find((f) => f.id === c.id).value;
            }
        },
        false,
      );
      await this.flush(true);
    },
    keepCopy() {
      if (!this.doc) return;
      download(
        new Blob([JSON.stringify(this.doc, null, 2)], { type: 'application/json' }),
        this.file.ref + '-local.cdm.json',
      );
    },
    async command(target, body, message, opts = {}) {
      if (!this.file || this.loading || this.switching) return;
      return this.task(async () => {
        const scope = this.scope;
        this.commandPending = true;
        try {
          if (!(await this.flush()) || this.scope !== scope) return;
          const p = target.startsWith('dossiers/') ? target : 'acts/' + this.act.id + '/' + target;
          const result = await send(p, typeof body === 'function' ? body() : body, opts);
          if (scope !== this.scope) return;
          await this.refreshFile();
          await this.reload();
          if (scope !== this.scope) return;
          if (message) this.notify(message);
          return result;
        } finally {
          this.commandPending = false;
        }
      });
    },
    async validate() {
      return this.task(async () => {
        if (!(await this.flush())) return;
        const scope = this.scope,
          when = serial,
          rev = this.act.revisionId;
        const verify = await send('acts/' + this.act.id + '/document/validate', pin(this.act));
        if (this.scope !== scope || serial !== when || rev !== this.act?.revisionId || this.dirty) return;
        this.readiness = verify;
        this.notify(
          (this.portable ? 'الفحص المحلي: ' : 'تحقّق الخادم: ') +
            (verify.ready ? 'جاهز للمراجعة' : `${verify.errors.length} موانع`),
          verify.ready ? 'ok' : 'info',
        );
      });
    },
    async workflow(action) {
      if (this.busy || !(await this.flush())) return;
      const t = {
        submit: [
          'إرسال الإصدار للمراجعة؟',
          'سيُقفل التحرير إلى أن يُعيد المراجع المسودة للتعديل.',
          'إرسال للمراجعة',
        ],
        approve: [
          'اعتماد الإصدار داخليًا؟',
          'هذا قرار مراجعة تجريبي، وليس توقيعًا أو تصديقًا رسميًا.',
          'اعتماد داخلي',
        ],
        return: ['إعادة للكاتب', 'تظهر ملاحظتك على هذا الإصدار.', 'إعادة للتعديل'],
        reopen: ['إعادة فتح المسودة', 'ينتهي الاعتماد الحالي ويظل القرار محفوظًا في السجل.', 'إعادة الفتح'],
      }[action];
      if (['submit', 'approve'].includes(action) && !this.validation.ready) {
        this.side = 'check';
        if (this.tab === 'edit') this.sideOpen = true;
        else await this.selectTab('review');
        this.notify('أكمل متطلبات المراجعة أولًا.', 'info');
        return;
      }
      const h = this.act;
      const reason = await this.ask({
        title: t[0],
        body: this.file.ref + ' · الإصدار ' + h.ordinal + ' — ' + t[1],
        ok: t[2],
        reason: ['return', 'reopen'].includes(action),
      });
      if (!reason) return;
      if (
        await this.command(
          'reviews',
          {
            ...pin(h),
            action,
            expectedStateVersion: h.stateVersion,
            reason: typeof reason === 'string' ? reason : '',
          },
          'تم تسجيل القرار على الإصدار ' + h.ordinal,
        )
      ) {
        this.log = [];
        this.redo = [];
        await this.selectTab('review');
      }
    },
    async fetchOutput(item, link = null) {
      if (!this.file || this.switching) return false;
      const scope = this.scope,
        ref = this.file.ref;
      const data = await getBlob('artifacts/' + item.artifact);
      if (scope !== this.scope || this.loading) return false;
      if (link) {
        // Re-read only for the current draft. An explicitly selected historical
        // revision is allowed to be older than the current head.
        const head = link.latest ? (await get('dossiers/' + this.file.id)).act : null;
        if (this.loading || scope !== this.scope || this.reauth) return false;
        if (
          link.scope !== scope ||
          this.switching ||
          this.user?.login !== link.account ||
          this.file?.ref !== ref ||
          link.actor !== this.act?.id ||
          this.tab !== link.tab
        )
          return false;
        if (
          link.latest &&
          (head?.id !== link.actor ||
            head?.revisionId !== link.latest ||
            head?.contentSha256 !== this.act.contentSha256 ||
            this.act.revisionId !== link.latest ||
            this.dirty ||
            this.saving ||
            this.conflict)
        ) {
          this.notify('تغيّرت المسودة أثناء تجهيزها. أعِد فتح الطباعة بعد الحفظ.', 'info');
          return false;
        }
        return draft(this, data, ref, item.ordinal, !link.latest);
      }
      download(data, `${ref}-r${item.ordinal}.docx`);
      return true;
    },
    async word(version = null, toTools = false) {
      if (toTools && (this.reader || room.current || this.reauth || this.switching)) return;
      const handoffTab = this.tab;
      if (this.wordBusy || this.busy || !this.act || this.loading) return;
      const scope = this.scope;
      if (!version && !(await this.flush())) return;
      if (this.scope !== scope || this.wordBusy || this.busy || this.loading) return;
      if (!version && this.textErrors.length) {
        this.side = 'check';
        this.sideOpen = true;
        if (!['edit', 'review', 'preview'].includes(this.tab)) await this.selectTab('review');
        this.notify('عالج موانع نص المسودة قبل إخراج Word.', 'info');
        return;
      }
      const a = this.act;
      const n = version?.ordinal || a.ordinal;
      const link = toTools
        ? {
            tab: handoffTab,
            account: this.user.login,
            actor: a.id,
            scope,
            latest: version ? null : a.revisionId,
          }
        : null;
      this.wordBusy = String(n);
      try {
        let j = await send('acts/' + a.id + '/renders', {
          ...pin(version || a),
          purpose: 'review',
          locales: ['ar'],
          format: 'docx',
          layoutVersionId: 'review.ar.v1',
        });
        for (let i = 0; i < 36 && j.state !== 'done' && j.state !== 'failed'; i++) {
          await pause(350);
          if (this.scope !== scope) return;
          j = await get('jobs/' + j.id);
        }
        if (this.scope !== scope) return;
        if (j.state === 'failed')
          throw new Notice('أوقِفت مهمة Word. أعد المحاولة بعد مراجعة الإذن ونسخة المولّد.');
        if (j.state === 'done') {
          if ((await this.fetchOutput({ artifact: j.resultId, ordinal: n }, link)) && !toTools)
            this.notify('تم تجهيز مسودة Word · الإصدار ' + n);
        } else this.notify('سيظهر الملف في قائمة المخرجات بعد اكتمال المهمة.', 'info');
      } catch (e) {
        if (this.scope === scope) this.error(e);
      } finally {
        if (this.scope === scope) {
          this.wordBusy = '';
          if (!this.commandPending) await this.refreshFile().catch((e) => this.error(e));
        }
      }
    },
  },
});
