import { createApp, h } from 'vue';
import * as svg from './icons.mjs';
import { segments } from '../core/search.mjs';
import { dictionary } from './labels.mjs';
import View from './View.vue';
const app = createApp(View);
app.component('I', (props) =>
  h(svg[props.n] || svg.dot, {
    size: props.z || 18,
    'aria-hidden': true,
    'stroke-width': props.weight || 1.85,
    class: 'i',
  }),
);
app.component('Badge', (props) => {
  const k = props.state || 'draft';
  return h('span', { class: 'badge ' + k }, [
    h(svg[dictionary[k][2]], { size: 14, 'aria-hidden': true, 'stroke-width': 2 }),
    dictionary[k][0],
  ]);
});
app.component('Paint', (props) =>
  h(
    'span',
    props.q
      ? segments(props.text, props.q).map(([hit, s]) => (hit ? h('mark', { class: 'hit' }, s) : s))
      : props.text,
  ),
);
app.mount('#app');
