// A complete *synthetic* REST contract transcript, not requests to a web service.
// Regenerate with: node tests/make-trace.cjs > demo-trace.json
'use strict';
const { digest } = require('../reference/digest.cjs');
const base = require('../fixtures/v2/sale.cdm.json');
const doc = structuredClone(base);
doc.fields.find((f) => f.id === 'seller').value = 'طرف اختباري بديل';
const D = '/acts/{actId}/document',
  A = 'demo-office-sale',
  key = 'save-02';
const revision = (n, c) => ({
  actId: A,
  revisionId: 'r' + n,
  ordinal: n,
  changed: true,
  contentSha256: digest(c),
});
const tag = (n) => '"a.r' + n + '.json"';
const responseHead = (n, doc) => ({
  ETag: tag(n),
  'X-Revision-Id': 'r' + n,
  'X-Content-SHA256': digest(doc),
});
const headers = { 'If-Match': tag(1), 'Idempotency-Key': key };
const patch = { entries: [{ key: 'seller', value: 'طرف اختباري بديل', occurrenceId: 'occ.3' }] };
const dReq = { operation: 'applyBindings', path: { actId: A }, headers, body: patch };
let i = 0;
const error = (code) => ({ error: { code, message: 'Synthetic check only', traceId: 't' + ++i } });
const read = (n, d) => ({
  operation: 'readDocument',
  path: { actId: A },
  status: 200,
  bodyOut: d,
  headersOut: responseHead(n, d),
});
const trace = [
  read(1, base),
  { ...dReq, status: 200, bodyOut: revision(2, doc) },
  { ...dReq, status: 200, bodyOut: revision(2, doc) },
  {
    ...dReq,
    headers: { ...headers, 'Idempotency-Key': 'save-03' },
    status: 412,
    bodyOut: error('ETAG_STALE'),
  },
  {
    ...dReq,
    body: { entries: [{ key: 'seller', value: 'ألف' }] },
    status: 409,
    bodyOut: error('KEY_REUSE'),
  },
  read(2, doc),
  {
    ...dReq,
    headers: { 'Idempotency-Key': 'save-04', 'If-Match': tag(2) },
    body: {
      entries: [
        { key: 'seller', value: 'ألف' },
        { key: 'seller', value: 'باء' },
        { key: 'city', value: 'مدينة اختبار' },
      ],
    },
    status: 422,
    bodyOut: error('CONFLICT'),
  },
  {
    ...dReq,
    headers: { 'Idempotency-Key': 'save-05', 'If-Match': tag(2) },
    status: 200,
    bodyOut: { ...revision(2, doc), changed: false },
  },
  {
    operation: 'requestRender',
    path: { actId: A },
    headers: { 'Idempotency-Key': 'job-01' },
    body: {
      revisionId: 'r2',
      contentSha256: digest(doc),
      layoutVersionId: 'review.ar.v2',
      locales: ['ar'],
      format: 'docx',
      purpose: 'review',
    },
    status: 202,
    bodyOut: { id: 'jobA', state: 'pending' },
  },
  {
    operation: 'readJob',
    path: { jobId: 'jobA' },
    status: 200,
    bodyOut: {
      id: 'jobA',
      state: 'done',
      resultId: 'artifactA',
      digest: digest('demonstration-only-not-a-real-file'),
    },
  },
];
console.log(
  JSON.stringify(
    {
      notice:
        'Illustration only. No application server. Access token omitted. Last job digest is illustrative.',
      trace,
    },
    null,
    2,
  ),
);
