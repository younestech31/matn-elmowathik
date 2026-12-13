<script setup>
import { sumKeys } from '../../domain/flow.mjs';
import { amountNames } from '../../domain/flow-paper.mjs';
import { fmt } from '../funds.mjs';
defineProps({ values: Object });
</script>
<template>
  <div class="fl-amounts">
    <div
      v-for="k of sumKeys"
      :data-sum="k"
      :class="{
        'fl-strong': ['total', 'price'].includes(k),
        'fl-subtotal': ['officeTotal', 'thirdTotal'].includes(k),
      }"
    >
      <span
        >{{ amountNames[k][0] }}<small lang="fr" dir="ltr">{{ amountNames[k][1] }}</small></span
      ><bdi dir="ltr">{{ fmt(values[k]) }}</bdi>
    </div>
  </div>
</template>
