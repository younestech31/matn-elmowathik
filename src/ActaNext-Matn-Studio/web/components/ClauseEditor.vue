<script setup>
import { Editor, EditorContent, Node, Mark } from '@tiptap/vue-3';
import { Fragment } from '@tiptap/pm/model';
import { shallowRef, onBeforeUnmount, onMounted, watchEffect, watch } from 'vue';
import { useDesk } from '../store';
import { toInline, toRuns, copyWithin, pasteWithin, clipboardRange } from '../inline';
import { fieldRun, fieldValue } from '../../domain/document.mjs';
const props = defineProps({ clause: Object });
const emit = defineEmits(['active', 'bold']);
const s = useDesk(),
  editor = shallowRef(null),
  uid = props.clause.uid;
const Doc = Node.create({ name: 'doc', topNode: true, content: 'paragraph' });
const Paragraph = Node.create({
  name: 'paragraph',
  group: 'block',
  content: 'inline*',
  renderHTML: () => ['p', { dir: 'rtl' }, 0],
  parseHTML: () => [{ tag: 'p' }],
});
const Text = Node.create({ name: 'text', group: 'inline' });
const Bold = Mark.create({
  name: 'bold',
  parseHTML: () => [{ tag: 'strong' }],
  renderHTML: () => ['strong', 0],
  addKeyboardShortcuts() {
    return { 'Mod-b': () => this.editor.commands.toggleMark('bold') };
  },
});
const Break = Node.create({
  name: 'hardBreak',
  inline: true,
  group: 'inline',
  selectable: false,
  renderHTML: () => ['br'],
  parseHTML: () => [{ tag: 'br' }],
  addKeyboardShortcuts() {
    const br = () => this.editor.commands.insertContent({ type: 'hardBreak' });
    return { Enter: br, 'Shift-Enter': br };
  },
});
const Slot = Node.create({
  name: 'fieldRef',
  inline: true,
  group: 'inline',
  atom: true,
  selectable: true,
  draggable: false,
  addAttributes() {
    return { uid: { default: '' }, key: { default: '' } };
  },
  renderHTML({ node }) {
    return [
      'span',
      { 'data-matn-slot': node.attrs.uid },
      fieldValue(s.doc?.fields?.find((f) => f.id === node.attrs.key)),
    ];
  },
  addNodeView() {
    return ({ node }) => {
      const dom = document.createElement('button');
      dom.type = 'button';
      dom.className = 'token';
      dom.contentEditable = 'false';
      dom.dir = 'auto';
      dom.dataset.occurrence = node.attrs.uid;
      dom.dataset.field = node.attrs.key;
      const stop = watchEffect(() => {
        let k = node.attrs.key,
          f = s.doc?.fields?.find((f) => f.id === k);
        if (!f) return;
        dom.textContent = fieldValue(f);
        dom.classList.toggle('missing', !f.value && f.required);
        dom.classList.toggle('highlight', s.focusField === k);
        dom.title = f.labels.ar + ' · انقر لتعديل كل المواضع';
        dom.setAttribute('aria-label', f.labels.ar + ': ' + dom.textContent);
      });
      dom.addEventListener('mousedown', (e) => e.preventDefault());
      dom.addEventListener('click', (e) => {
        e.preventDefault();
        e.stopPropagation();
        emit('active', uid);
        s.pickField(node.attrs.key);
      });
      return {
        dom,
        destroy: stop,
        ignoreMutation: () => true,
        stopEvent: (e) => e.type !== 'copy' && e.type !== 'cut',
      };
    };
  },
});
function changed({ editor: ed }) {
  const rs = toRuns(ed.getJSON().content[0].content);
  s.mutate('content.' + uid, (d) => {
    d.clauses.find((x) => x.uid === uid).variants.ar.runs = rs;
  });
  emit('bold', uid, ed.isActive('bold'));
}
function focused({ editor: ed }) {
  emit('active', uid);
  emit('bold', uid, ed.isActive('bold'));
}
onMounted(() => {
  editor.value = new Editor({
    injectCSS: false,
    extensions: [Doc, Paragraph, Text, Bold, Break, Slot],
    editable: s.editable && !s.conflict,
    content: {
      type: 'doc',
      content: [{ type: 'paragraph', content: toInline(props.clause.variants.ar.runs) }],
    },
    editorProps: {
      attributes: {
        'aria-label': 'متن ' + props.clause.variants.ar.title,
        'aria-multiline': 'true',
        dir: 'rtl',
        spellcheck: 'false',
      },
      handleDOMEvents: {
        copy: (view, e) => copyWithin(view, e, false, s),
        cut: (view, e) => copyWithin(view, e, true, s),
        drop: (v, e) => {
          e.preventDefault();
          return true;
        },
        dragstart: (v, e) => {
          e.preventDefault();
          return true;
        },
      },
      handlePaste(view, e) {
        e.preventDefault();
        try {
          if (!s.editable || s.conflict) return true;
          const { from, to } = clipboardRange(view);
          const nodes = pasteWithin(e, s);
          if (nodes.length)
            view.dispatch(
              view.state.tr
                .replaceWith(
                  from,
                  to,
                  Fragment.fromArray(nodes.map((n) => view.state.schema.nodeFromJSON(n))),
                )
                .scrollIntoView(),
            );
        } catch (e) {
          s.notify('لم يُلصق المحتوى. استخدم نصًا أقصر.', 'error');
        }
        return true;
      },
    },
    onFocus: focused,
    onUpdate: changed,
    onSelectionUpdate: focused,
  });
});
watch(
  () => s.editable && !s.conflict,
  (v) => editor.value?.setEditable(v, false),
);
onBeforeUnmount(() => editor.value?.destroy());
defineExpose({
  insert(k) {
    editor.value
      .chain()
      .focus()
      .insertContent(toInline([fieldRun(k)]))
      .run();
  },
  bold() {
    const ed = editor.value;
    ed.chain().focus().toggleMark('bold').run();
    emit('bold', uid, ed.isActive('bold'));
  },
  focus() {
    editor.value?.commands.focus('end');
  },
});
</script>
<template>
  <EditorContent :editor="editor" class="editable-clause" :style="{ textAlign: clause.align }" />
</template>
