<script setup>
import { computed, ref } from 'vue';
import { useDesk } from '../store';
import { stampTime } from '../common';
import { fmt, formula, rateText, exportJson } from '../funds.mjs';
const s = useDesk(),
  props = defineProps({ book: Object, selected: Object, writable: Boolean }),
  emit = defineEmits(['open', 'choose']);
const c = computed(() => props.selected?.calculation),
  stale = computed(
    () => s.act.revisionId !== c.value?.revisionId || s.act.contentSha256 !== c.value?.contentSha256,
  );
const active = computed(() => props.book.posted?.quoteId === props.selected?.quoteId);
const expanded = ref('');
</script>
<template>
  <div class="quote-pane">
    <div class="between allow-wrap">
      <h2>{{ active && c ? 'التقدير المرحّل' : 'تقدير المصاريف' }}</h2>
      <button
        v-if="writable && !book.posted"
        :class="['btn', 'new-calculation', !c || stale || !c.totalMinor ? 'solid' : 'softgreen']"
        @click="emit('open', 'quote')"
      >
        <I name="Calculator" :size="16" />{{ c ? 'تقدير جديد' : 'حساب المصاريف' }}
      </button>
    </div>
    <Empty
      v-if="!c"
      icon="Calculator"
      text="لم يُحسب تقدير لهذا العقد"
      sub="يختار النظام تعريفة البيع حسب تاريخ التحرير في المراجعة المحفوظة."
    />
    <template v-else>
      <label v-if="book.quotes.length > 1" class="choose-estimate"
        >التقديرات المحفوظة<select :value="selected.quoteId" @change="emit('choose', $event.target.value)">
          <option v-for="item of book.quotes" :key="item.quoteId" :value="item.quoteId">
            #{{ item.seq }} · {{ item.calculation.reference }} · إصدار {{ item.calculation.ordinal }} ·
            {{ fmt(item.calculation.totalMinor) }} {{ item.calculation.totalMinor ? 'دج' : 'غير مكتمل' }}
            {{ item.quoteId === book.posted?.quoteId ? ' · مرحّل' : '' }}
          </option>
        </select></label
      >
      <div class="quote-meta">
        <bdi dir="ltr">{{ c.reference }}</bdi
        ><span>إصدار {{ c.ordinal }}</span
        ><span>{{
          c.units === 1 ? 'وحدة عمل واحدة' : c.units === 2 ? 'وحدتا عمل' : c.units + ' وحدات عمل'
        }}</span
        ><span>{{ stampTime(selected.at) }}</span>
      </div>
      <div v-if="stale && !active" class="pin-warning">
        هذا التقدير من مراجعة سابقة. ثمنها <bdi>{{ fmt(c.basisMinor) }}</bdi> دج بتاريخ
        <bdi>{{ c.effectiveDate }}</bdi
        >. احسب تقديرًا جديدًا قبل الترحيل.
      </div>
      <div class="pin-warning quote-blocked" v-if="!c.totalMinor">
        <I name="TriangleAlert" :size="17" />سعر وحدة العمل غير محدد. المجموع جزئي فقط، ولا يمكن ترحيله أو
        تحصيله.
      </div>
      <div class="line-table">
        <div class="calc-row calc-head">
          <span>البند</span><span>طريقة الحساب</span><span>المبلغ (دج)</span>
        </div>
        <template v-for="line of c.lines" :key="line.code">
          <button
            class="calc-row calc-item"
            :data-line="line.code"
            :aria-expanded="expanded === line.code"
            @click="expanded = expanded === line.code ? '' : line.code"
          >
            <span
              ><I :name="expanded === line.code ? 'ChevronDown' : 'ChevronLeft'" :size="14" /><strong>{{
                line.label.ar
              }}</strong></span
            >
            <span>{{ formula(line) }}</span
            ><bdi dir="ltr">{{ fmt(line.amountMinor) }}</bdi>
          </button>
          <div v-if="expanded === line.code" class="calc-detail">
            <div>
              <bdi>{{ line.ref }}</bdi> · <bdi lang="fr">{{ line.label.fr }}</bdi> ·
              {{ line.bucket === 'office' ? 'حصة المكتب' : 'لحساب الغير' }}
            </div>
            <div v-if="line.basisMinor">
              الأساس: <bdi>{{ fmt(line.basisMinor) }}</bdi> دج · بعد التقريب:
              <bdi>{{ fmt(line.roundedMinor) }}</bdi> دج
            </div>
            <div v-for="(part, i) of line.steps" :key="i">
              الشريحة {{ i + 1 }}: <bdi dir="ltr">{{ fmt(part.sliceMinor) }} × {{ rateText(part.bps) }}</bdi>
            </div>
            <div v-if="line.cap || line.floor">
              {{ line.cap ? 'سقف' : 'حد أدنى' }} <bdi>{{ fmt(line.cap || line.floor) }}</bdi> دج ·
              {{ line.limit ? 'طُبّق' : 'لم يغيّر السطر' }}
            </div>
          </div>
        </template>
      </div>
      <div class="quote-result" :class="{ incomplete: !c.totalMinor }">
        <span>{{ c.totalMinor ? 'الإجمالي التدريبي' : 'المجموع الجزئي' }}</span
        ><strong
          ><bdi dir="ltr" class="quote-total">{{ fmt(c.totalMinor || c.subtotalMinor) }}</bdi> دج</strong
        >
      </div>
      <div class="qparts">
        <span
          >للمكتب <bdi>{{ fmt(c.officeMinor) }}</bdi></span
        ><span
          >لحساب الغير <bdi>{{ fmt(c.thirdMinor) }}</bdi></span
        >
      </div>
      <div class="quote-footer">
        <button
          class="textbtn quote-json"
          @click="exportJson(selected, 'SIM-' + s.file.ref + '-quote-' + selected.seq)"
        >
          <I name="Download" :size="15" />تفصيل JSON
        </button>
        <button
          v-if="writable && !book.posted"
          class="btn solid post-quote"
          :disabled="stale || !c.totalMinor || c.scheme !== 'lab'"
          @click="emit('open', 'post')"
        >
          <I name="Lock" :size="16" />ترحيل التقدير
        </button>
        <span v-else-if="active" class="money-status settled">مرحّل</span>
      </div>
      <details class="trace-box quote-words">
        <summary>المبالغ بالحروف · عربي وفرنسي</summary>
        <template
          v-for="[name, words] in [
            ['ثمن البيع', c.basisWords],
            ['الإجمالي', c.words],
          ]"
          ><div v-if="words" class="written-amount">
            <b>{{ name }}</b>
            <p>{{ words.ar }}</p>
            <p dir="ltr" lang="fr">{{ words.fr }}</p>
          </div></template
        >
      </details>
      <details class="trace-box quote-trace">
        <summary>الإصدار والبصمات</summary>
        <p>
          {{ s.person(selected.by) }} · عقد بيع · {{ c.reference }} · من <bdi>{{ c.validFrom }}</bdi> إلى ما
          قبل <bdi>{{ c.validTo }}</bdi>
        </p>
        <p>
          التقريب على السطر عند نصف السنتيم إلى الأعلى. تنطبق الحدود بعد التقريب. نسب التدريب ليست تعريفة
          قانونية.
        </p>
        <p
          v-for="[k, v] in [
            ['المراجعة', c.contentSha256],
            ['التعريفة', c.ruleSha],
            ['التقدير', selected.quoteSha],
          ]"
        >
          {{ k }} · SHA-256 <code>{{ v }}</code>
        </p>
      </details>
    </template>
  </div>
</template>
