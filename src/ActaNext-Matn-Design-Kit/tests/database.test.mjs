/* Embedded PostgreSQL-compatible WASM kernel. No untrusted SQL, server or network target. */
import { PGlite } from '@electric-sql/pglite';
import fs from 'node:fs';
import { test, before, after } from 'node:test';
import assert from 'node:assert/strict';
const db = new PGlite();
const exec = (q) => db.exec(q);
const rows = async (q) => (await db.query(q)).rows;
const count = async (name) => Number((await rows(`SELECT count(*) n FROM ${name}`))[0].n);
const checkDeny = async (q, pattern) => {
  try {
    await assert.rejects(exec(q), pattern);
  } finally {
    await exec('ROLLBACK');
  }
};
const sha = (s = 'a') => s.repeat(64);
const insertRole = `INSERT INTO revision_roles VALUES ('A','act','r1','sellerA','seller','pa','self',NULL,NULL)`;
const render = (
  name,
  rev = 'r1',
  hash = sha(),
  review = "'review1','approve'",
  format = 'pdfa-3b',
) =>
  `INSERT INTO render_jobs VALUES('A','${name}','act','${rev}','${hash}',${review},'layout','${sha('b')}','${sha('c')}','ar','${format}','final')`;
before(async () => {
  await exec(fs.readFileSync(new URL('../db/001-core.sql', import.meta.url), 'utf8'));
  await exec(`CREATE ROLE ax_test NOLOGIN NOSUPERUSER NOBYPASSRLS; GRANT USAGE ON SCHEMA ax TO ax_test; GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA ax TO ax_test;
 SET search_path=ax,pg_catalog; SET ROLE ax_test;`);
  for (const office of ['A', 'B'])
    await exec(`BEGIN; SET LOCAL ax.office='${office}';
 INSERT INTO offices VALUES('${office}','demo');
 INSERT INTO members VALUES('${office}','author',true),('${office}','reviewer',true);
 INSERT INTO type_versions VALUES('${office}','sale','sale',1,'{}');
 INSERT INTO party_versions VALUES('${office}','p${office.toLowerCase()}','p',1,'person','blobref');
 INSERT INTO dossiers(office_id,dossier_id,type_version_id,owner_id,intake_ref,state) VALUES('${office}','dos','sale','author','intake','open');
 INSERT INTO acts(office_id,act_id,dossier_id,head_id,head_no) VALUES('${office}','act','dos','r1',1);
 INSERT INTO revisions(office_id,act_id,revision_id,ordinal,author_id,cdm,content_sha) VALUES('${office}','act','r1',1,'author','{"format":"actanext.cdm","version":2}','${sha()}');
 INSERT INTO layout_versions VALUES('${office}','layout','AR','${sha('a')}'); COMMIT;`);
});
after(async () => await db.close());
test('DB01 · all 25 tables use forced RLS; unset context is empty', async () => {
  const r = await rows(
    "select count(*) from pg_class where relnamespace='ax'::regnamespace and relkind='r' and relrowsecurity and relforcerowsecurity",
  );
  assert.equal(Number(r[0].count), 25);
  assert.equal(await count('acts'), 0);
});
test('DB02 · two offices share test IDs but never read each other; local selection expires', async () => {
  for (const o of ['A', 'B']) {
    await exec(`BEGIN; SET LOCAL ax.office='${o}'`);
    assert.deepEqual(
      (await rows('SELECT office_id FROM revisions')).map((x) => x.office_id),
      [o],
    );
    await exec('COMMIT');
    assert.equal(await count('revisions'), 0);
  }
  await exec("SET ax.office='A'");
});
test('DB03 · reject a write tagged for another office', async () =>
  await checkDeny("INSERT INTO members VALUES('B','invalid',true)", /row-level security/i));
test('DB04 · composite foreign key prevents a link to a party version in B', async () => {
  await checkDeny(insertRole.replace("'pa'", "'pb'"), /foreign key/i);
  await exec(insertRole);
  assert.equal(await count('revision_roles'), 1);
});
test('DB05 · editing a saved revision or deleting it fails', async () => {
  await checkDeny("UPDATE revisions SET cdm='{}'", /APPEND_ONLY/);
  await checkDeny('DELETE FROM revisions', /APPEND_ONLY/);
});
test('DB06 · a missing head causes commit rollback', async () => {
  await checkDeny(
    "BEGIN; INSERT INTO acts(office_id,act_id,dossier_id,head_id,head_no) VALUES('A','extra','dos','unknown',1); COMMIT;",
    /foreign key/i,
  );
  assert.equal(await count('acts'), 1);
});
test('DB07 · a revision author cannot approve that same revision', async () => {
  const approval = `INSERT INTO reviews(office_id,act_id,revision_id,review_id,content_sha,reviewer_id,decision,rules_sha) VALUES('A','act','r1','review1','${sha()}','author','approve','${sha('b')}')`;
  await checkDeny(approval, /SEPARATION_REQUIRED/);
  await exec(approval.replace("'author'", "'reviewer'"));
  assert.equal(await count('reviews'), 1);
});
test('DB08 · a final job requires an approval, correct hash and archival format', async () => {
  await checkDeny(render('bad', 'r1', sha(), 'null,null'), /check constraint/i);
  await checkDeny(render('bad', 'r1', sha('d')), /foreign key/i);
  await checkDeny(render('bad', 'r1', sha(), "'review1','approve'", 'docx'), /check constraint/i);
  await exec(render('ok'));
  assert.equal(await count('render_jobs'), 1);
});
test('DB09 · one render context accepts one job; only one immutable output per job', async () => {
  await checkDeny(render('again'), /unique constraint/i);
  const sql = `INSERT INTO artifacts(office_id,artifact_id,job_id,blob_ref,bytes_sha) VALUES('A','file1','ok','blobref','${sha()}')`;
  await exec(sql);
  await checkDeny(sql.replace('file1', 'file2'), /unique constraint/i);
  await checkDeny("UPDATE artifacts SET blob_ref='new'", /APPEND_ONLY/);
});
test('DB10 · receipts and audit are append-only, outbox references a real event', async () => {
  const rec = `INSERT INTO receipts(office_id,actor_id,request_key,intent_sha,status_code,safe_response) VALUES('A','author','K1','${sha()}',200,'{}')`;
  await exec(rec);
  await checkDeny(rec, /unique constraint/i);
  await checkDeny('DELETE FROM receipts', /APPEND_ONLY/);
  const ob =
    "INSERT INTO outbox(office_id,event_id,event_kind,payload_ref) VALUES('A','event1','VersionSaved','rev:r1')";
  await checkDeny(ob, /foreign key/i);
  await exec(
    `BEGIN; INSERT INTO audit_events(office_id,event_id,actor_id,aggregate_id,action,change_sha) VALUES('A','event1','author','act','VersionSaved','${sha()}');${ob};COMMIT;`,
  );
  await checkDeny('DELETE FROM audit_events', /APPEND_ONLY/);
});
test('DB11 · missing unit price blocks posting and receipt of funds', async () => {
  await exec(
    `INSERT INTO rule_versions VALUES('A','v1','NOT LEGAL: fixture','2026-01-01',null,'${sha()}');INSERT INTO quotes VALUES('A','estimate','act','r1','${sha()}','v1','2026-01-02','${sha('b')}',32192500,null,ARRAY['unit_price'],'[]')`,
  );
  await checkDeny(
    "INSERT INTO postings(office_id,quote_id,posted_by,total) VALUES('A','estimate','author',32192500)",
    /foreign key/i,
  );
  await checkDeny(
    "INSERT INTO payments VALUES('A','p1','estimate','cash',100,null,'cleared',1)",
    /foreign key/i,
  );
});
test('DB12 · new head requires the correct base; old job still pins r1', async () => {
  await exec(`BEGIN;INSERT INTO revisions(office_id,act_id,revision_id,ordinal,author_id,cdm,content_sha) VALUES ('A','act','r2',2,'author','{"format":"actanext.cdm","version":2}','${sha('e')}');
 UPDATE acts SET head_id='r2',head_no=2 WHERE office_id='A' and act_id='act' and head_id='r1';COMMIT;`);
  const stale = await db.query(
    "UPDATE acts SET state_version=state_version+1 WHERE office_id='A' and act_id='act' and head_id='r1' RETURNING head_id",
  );
  assert.equal(stale.rows.length, 0);
  await checkDeny("UPDATE acts SET head_no=1,head_id='r1'", /HEAD_MUST_ADVANCE/);
  assert.equal((await rows('SELECT revision_id FROM render_jobs'))[0].revision_id, 'r1');
});
