<script setup>
import { ref } from 'vue';
import { useDesk } from '../store';
import { outlineClause } from '../extract.mjs';
import { getTemplate } from '../../domain/document.mjs';
import { conditions, markers } from '../../domain/studio.mjs';
import RecipeText from './RecipeText.vue';
const s = useDesk(),
  reviewed = ref(false);
const scope = s.scope,
  actor = s.user.id,
  rev = s.act.revisionId;
const { recipe, issue } = outlineClause(s.doc, s.focusClause, s.file.form.type, s.studio);
function close() {
  s.modal = '';
}
async function next() {
  if (!recipe || !reviewed.value || s.busy || s.commandPending) return;
  if (s.scope !== scope || !s.editable || rev !== s.act?.revisionId || s.dirty || s.saving || s.conflict) {
    close();
    s.notify('تغيّر الإصدار. راجع البند من جديد.', 'info');
    return;
  }
  if ((await s.go('models', '', 'library')) && s.page === 'models' && s.user?.id === actor && s.writer)
    await s.newRecipe(recipe);
}
</script>
<template>
  <Modal title="اقتراح بند للمكتبة" width="625" @close="close">
    <div class="extract-clause stack">
      <div v-if="issue" class="notice warning">
        <I name="CircleAlert" />
        <div>
          <b>لم يُنقل البند</b>
          <p>{{ issue }}</p>
        </div>
      </div>
      <template v-else>
        <div class="between allow-wrap">
          <span class="good flex"
            ><I name="Braces" :size="17" />مواضع مرتبطة: {{ markers(recipe.text).length }}</span
          ><small
            >{{ getTemplate(recipe.type).label }} · {{ recipe.category }} ·
            {{ conditions[recipe.when] }}</small
          >
        </div>
        <div class="sample-proposal">
          <h3>{{ recipe.name }}</h3>
          <p><RecipeText :text="recipe.text" /></p>
        </div>
        <div class="notice warning">
          <I name="ShieldCheck" />
          <div>
            <b>انتبه إلى النصّ الحرّ</b>
            <p>
              تنتقل رموز الحقول دون قيمها. قد تبقى أسماء أو مراجع كتبتها يدويًا. سيطّلع فريق المكتب على
              المسودة بعد حفظها.
            </p>
          </div>
        </div>
        <label class="check-inline"
          ><input type="checkbox" v-model="reviewed" />راجعتُ العنوان والمتن، ولا توجد بيانات تخصّ
          الملف.</label
        >
        <small>ستفتح مسودة مستقلة غير محفوظة. لن يتغيّر العقد ولن يُنشر البند تلقائيًا.</small>
      </template>
    </div>
    <template #footer
      ><button class="btn solid extract-next" v-if="recipe" :disabled="!reviewed || !!s.busy" @click="next">
        <I name="NotebookPen" :size="16" />فتح في الاستوديو</button
      ><button class="btn plain" @click="close">العودة إلى العقد</button></template
    >
  </Modal>
</template>
