// Compatibility of the shared Matn field formatter with AXF arithmetic. Exercising the old
// in-memory project representation does not authorize importing it into a server dossier.
import test from 'node:test';
import assert from 'node:assert/strict';
import { fromDzd, displayMinor } from '../domain/amount.mjs';
import C from '../domain/core.cjs';
import W from '../domain/docx.cjs';
const specimen = () =>
  C.cleanProject({
    title: 'تجربة التطابق',
    ref: 'LAB-01',
    sample: true,
    fields: [
      { kind: 'money', id: 'price', label: 'ثمن البيع', value: '8500000.17', required: true },
      { kind: 'date', id: 'date', label: 'تاريخ التحرير', value: '2026-07-01', required: true },
    ],
    sections: [
      { id: 'sale', title: 'التصريح', text: 'حرّر يوم {{date}} لقاء **{{price}}**.' },
      { id: 'summary', title: 'مراجعة', text: 'تأكيد ثمن البيع {{price}}.' },
    ],
  });
test('Value compatibility: Arabic and Persian digits, grouped amounts, centimes, minimum and maximum sale price', () => {
  for (const x of ['٠٫٠١', '۸٬۵۰۰٬۰۰۰٫۱۷', '٨ ٥٠٠ ٠٠٠,٠٠', '000225000.20', '1', '9999999999999.99']) {
    const d = specimen(),
      r = C.reconcile(d, [{ key: 'price', value: x }]);
    assert.equal(r.ok, true);
    const normalized = C.valueCheck(r.doc.fields[0]);
    assert.equal(normalized.error, '');
    const printed = displayMinor(fromDzd(normalized.value)) + ' دج';
    assert.equal(C.format(r.doc.fields[0]), printed);
    assert.equal(C.plain(r.doc).split(printed).length, 3);
    assert.equal(C.uses(r.doc, 'price').length, 2);
    assert.equal(C.assess(r.doc).ready, true);
  }
  for (const bad of ['8 50 000', '0.001', '1e9', '-1', '1.50.00', '99999999999999.01']) {
    const d = specimen();
    const x = C.reconcile(d, [
      { key: 'price', value: bad },
      { key: 'date', value: '2026-07-02' },
    ]);
    assert(!x.ok);
    assert.deepEqual(x.doc, d);
  }
});
test('Value compatibility: placeholder round trip, no rendered price in fresh template, unresolved references refused', () => {
  const d = specimen(),
    literal = C.source(d);
  assert.equal(literal.split('[ثمن البيع]').length, 3);
  assert.ok(!literal.includes('8500000'));
  const reread = C.readSource(d, literal.replaceAll('\n', '\r\n'));
  assert.deepEqual(reread, d);
  const saved = JSON.stringify(C.project(reread));
  assert.deepEqual(C.importProject(saved), d);
  assert.throws(() => C.importProject(saved.replace('{{price}}', '{{bad}}')));
  const clean = C.freshTemplate(d);
  assert.equal(clean.ref, '');
  assert.ok(!C.assess(clean).ready && clean.fields.every((f) => f.value === ''));
  const withNew = C.readSource(clean, literal + '\n\n# تحقق\n[إقرار الثمن]');
  assert.equal(withNew.fields.length, 3);
  assert.ok(!C.assess(withNew).ready);
  assert.throws(() => C.readSource(d, '# ثمن\n[ثمن البيع'));
});
test('Value compatibility: a pinned Word snapshot stays immutable after a price change; stale and incomplete inputs fail', () => {
  const d = specimen(),
    head = C.commit(null, d, 0, 'تدريب', 100),
    pin = C.snap(head, 1);
  const bytes = W.make(pin);
  assert.equal(C.commit(head, d, 1), head);
  assert.throws(() => C.snap(head, 2), /STALE/);
  assert.throws(() => {
    pin.view.sections[0].runs[0].text = 'تغيير';
  });
  const changed = C.reconcile(d, [{ key: 'price', value: '225000' }]).doc;
  const v2 = C.commit(head, changed, 1);
  assert.throws(() => C.commit(head, changed, 0), /STALE/);
  assert.deepEqual(C.difference(head.doc, v2.doc), ['ثمن البيع']);
  assert.notDeepEqual(W.make(C.snap(v2, 2)), bytes);
  assert.deepEqual(W.make(C.snap(head, 1)), bytes);
  const clear = C.reconcile(changed, [], ['price']);
  assert.throws(() => C.snap(C.commit(v2, clear.doc, 2), 3));
});
