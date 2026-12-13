<script setup>
import { ref, onMounted, onBeforeUnmount } from 'vue';
import { useDesk } from '../store';
import { get } from '../api';
import { alerts, checkThat } from './model';
const s = useDesk(),
  rows = ref(null),
  error = ref(false),
  login = s.user.login,
  scope = s.scope;
let disposed = false;
const same = () =>
  !disposed && !s.reauth && !s.switching && s.scope === scope && s.user?.login === login && !s.reader;
onMounted(async () => {
  try {
    const board = await get('flow');
    if (!same()) return;
    checkThat(board.office === s.user.office);
    rows.value = alerts(board.items, s.user);
    s.trackingDue = rows.value.length;
  } catch (e) {
    if (!same()) return;
    error.value = true;
    if (e.status === 401) s.error(e);
  }
});
onBeforeUnmount(() => {
  disposed = true;
});
</script>
<template>
  <div class="flow-bell">
    <div class="block-title">
      <h3>متابعتي خلال أسبوع</h3>
      <span class="num" v-if="rows">{{ rows.length }}</span>
    </div>
    <small v-if="error">تعذّر جلب مواعيد المتابعة.</small>
    <small v-else-if="!rows">تحديث المواعيد…</small>
    <small v-else-if="!rows.length">لا إجراء قريبًا لدورك.</small>
    <button class="hit flow-bell-hit" v-for="item of rows?.slice(0, 4)" @click="s.go('flow', item.id)">
      <I name="CalendarClock" :size="17" /><span
        ><bdi dir="ltr">{{ item.ref }}</bdi
        ><small>{{ item.desc }}</small></span
      ><b :class="item.late ? 'bad' : 'good'">{{ item.when }}</b>
    </button>
    <button class="textbtn" @click="s.go('flow')">
      لوحة التسجيل والنشر<I name="ArrowLeft" :size="14" />
    </button>
  </div>
</template>
