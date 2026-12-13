/* AXJ/1 design example. Input is an already parsed and schema-checked JSON value.
   In production the raw decoder must ALSO reject duplicate keys and unsafe numbers
   before constructing an object. This is NOT JCS, a signature or evidence of time. */
'use strict';
const { createHash } = require('node:crypto');
const { canonical } = require('./canonical.cjs');
const digest = (data) => createHash('sha256').update(canonical(data), 'utf8').digest('hex');
module.exports = { digest, canonical };
