import { createApp } from 'vue';
import Desk from './Desk.vue';
import { start } from './engine.js';
import './base.css';
import './vault.css';
start()
  .then((engine) => createApp(Desk, { engine }).mount('#app'))
  .catch(() => {
    document.querySelector('#app').textContent =
      'تعذّر بدء مركز الطباعة. افتح النسخة الأصلية في متصفح حديث مع تفعيل JavaScript.';
  });
