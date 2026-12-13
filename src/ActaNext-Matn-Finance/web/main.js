import { createApp, h } from 'vue';
import { createPinia } from 'pinia';
import App from './App.vue';
import Icon from './icons.js';
import Modal from './components/Modal.vue';
import { stamp, states, typeIcon } from './common';
import './fonts/ibm.css';
import './fonts/amiri.css';
import './base.css';
import './office.css';
import './file.css';
import './studio.css';
import './finance.css';
const app = createApp(App);
app.use(createPinia());
app.component('I', Icon);
app.component('Modal', Modal);
app.component('Status', {
  props: ['state'],
  setup(p) {
    return () => h('span', { class: 'pill state-' + p.state }, [h('i'), states[p.state] || p.state]);
  },
});
app.component('Avatar', {
  props: ['person', 'tone'],
  setup(p) {
    return () => h('span', { class: 'avatar ' + (p.tone || ''), 'aria-hidden': true }, stamp(p.person));
  },
});
app.component('FileMark', {
  props: ['type'],
  setup(p) {
    return () => h('span', { class: 'filemark ' + p.type }, [h(Icon, { name: typeIcon[p.type], size: 20 })]);
  },
});
app.component('Empty', {
  props: ['icon', 'text', 'sub'],
  setup(p, { slots }) {
    return () =>
      h('div', { class: 'empty' }, [
        h('div', { class: 'blank-icon' }, h(Icon, { name: p.icon || 'FileSearch', size: 29 })),
        h('b', p.text || 'لا توجد نتائج'),
        p.sub ? h('p', p.sub) : null,
        slots.default?.(),
      ]);
  },
});
app.mount('#app');
