<script setup>
import { languages } from './labels.mjs';
const props = defineProps({ cfg: Object });
</script>
<template>
  <div class="two settings">
    <label
      >لغة القراءة<select data-id="lang" v-model="cfg.lang">
        <option v-for="(v, k) of languages" :value="k">{{ v }}</option>
      </select></label
    >
    <label
      >اتجاه الصفحات<select data-id="turn" v-model.number="cfg.turn">
        <option :value="0">كما في الأصل</option>
        <option :value="90">90° يمينًا</option>
        <option :value="180">180°</option>
        <option :value="270">90° يسارًا</option>
      </select></label
    >
  </div>
  <div class="two settings">
    <label
      >تقسيم النص<select data-id="layout" v-model="cfg.layout">
        <option value="auto">تلقائي</option>
        <option value="block">كتلة واحدة</option>
      </select></label
    >
    <label class="check adjust"
      ><input type="checkbox" data-id="deskew" v-model="cfg.deskew" />تصحيح الميل الخفيف</label
    >
  </div>
</template>
