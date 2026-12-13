-- ActaNext + Matn — proposed PostgreSQL reference kernel. Apply once to an EMPTY test DB only.
-- Not a migration of the observed site. File authorization, trusted tenant selection, rate
-- schedules, workflow guards, payload encryption and retention are application tasks too.
BEGIN;
CREATE SCHEMA ax;
SET LOCAL search_path = ax,pg_catalog;
CREATE DOMAIN ax.key AS text CHECK (VALUE ~ '^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$');
CREATE DOMAIN ax.sha AS text CHECK (VALUE ~ '^[a-f0-9]{64}$');
CREATE DOMAIN ax.minor AS bigint CHECK (VALUE BETWEEN 0 AND 999999999999999999);
CREATE TABLE offices (office_id ax.key PRIMARY KEY, label text NOT NULL);
CREATE TABLE members (
 office_id ax.key NOT NULL REFERENCES offices, member_id ax.key NOT NULL, enabled boolean NOT NULL,
 PRIMARY KEY(office_id,member_id));
CREATE TABLE type_versions (
 office_id ax.key NOT NULL REFERENCES offices, type_version_id ax.key NOT NULL, type_key ax.key NOT NULL,
 version_no int NOT NULL CHECK (version_no>0), requirements jsonb NOT NULL,
 PRIMARY KEY(office_id,type_version_id), UNIQUE(office_id,type_key,version_no));
CREATE TABLE party_versions (
 office_id ax.key NOT NULL REFERENCES offices, party_version_id ax.key NOT NULL, party_id ax.key NOT NULL,
 version_no int NOT NULL CHECK (version_no>0), kind text NOT NULL CHECK (kind IN ('person','organization')),
 sealed_payload_key text NOT NULL, PRIMARY KEY(office_id,party_version_id), UNIQUE(office_id,party_id,version_no));
CREATE TABLE asset_versions (
 office_id ax.key NOT NULL REFERENCES offices, asset_version_id ax.key NOT NULL, asset_id ax.key NOT NULL,
 version_no int NOT NULL CHECK (version_no>0), kind text NOT NULL, sealed_payload_key text NOT NULL,
 PRIMARY KEY(office_id,asset_version_id), UNIQUE(office_id,asset_id,version_no));
CREATE TABLE template_versions (
 office_id ax.key NOT NULL, template_version_id ax.key NOT NULL, type_version_id ax.key NOT NULL,
 template_id ax.key NOT NULL, semver text NOT NULL, source_sha ax.sha NOT NULL,
 PRIMARY KEY(office_id,template_version_id), UNIQUE(office_id,template_id,semver),
 FOREIGN KEY(office_id,type_version_id) REFERENCES type_versions);
CREATE TABLE clause_versions (
 office_id ax.key NOT NULL, clause_version_id ax.key NOT NULL, template_version_id ax.key NOT NULL,
 seq int NOT NULL CHECK(seq>0), protected boolean NOT NULL, source_sha ax.sha NOT NULL,
 PRIMARY KEY(office_id,clause_version_id), UNIQUE(office_id,template_version_id,seq),
 FOREIGN KEY(office_id,template_version_id) REFERENCES template_versions);
CREATE TABLE layout_versions (
 office_id ax.key NOT NULL REFERENCES offices, layout_version_id ax.key NOT NULL,
 family ax.key NOT NULL, source_sha ax.sha NOT NULL, PRIMARY KEY(office_id,layout_version_id));
CREATE TABLE dossiers (
 office_id ax.key NOT NULL, dossier_id ax.key NOT NULL, type_version_id ax.key NOT NULL, owner_id ax.key NOT NULL,
 intake_ref text NOT NULL, state ax.key NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(office_id,dossier_id), UNIQUE(office_id,intake_ref),
 FOREIGN KEY(office_id,type_version_id) REFERENCES type_versions,
 FOREIGN KEY(office_id,owner_id) REFERENCES members);
CREATE TABLE acts (
 office_id ax.key NOT NULL, act_id ax.key NOT NULL, dossier_id ax.key NOT NULL,
 head_id ax.key NOT NULL, head_no int NOT NULL CHECK (head_no>0),
 state_version int NOT NULL DEFAULT 1 CHECK(state_version>0), editorial_state text NOT NULL DEFAULT 'draft'
 CHECK(editorial_state IN ('draft','review','approved','sealed','cancelled')),
 PRIMARY KEY(office_id,act_id), FOREIGN KEY(office_id,dossier_id) REFERENCES dossiers);
CREATE INDEX act_dossier ON acts(office_id,dossier_id,editorial_state);
CREATE TABLE revisions (
 office_id ax.key NOT NULL, act_id ax.key NOT NULL, revision_id ax.key NOT NULL,
 ordinal int NOT NULL CHECK (ordinal>0), author_id ax.key NOT NULL, template_version_id ax.key,
 cdm jsonb NOT NULL CHECK (jsonb_typeof(cdm)='object' AND cdm @> '{"format":"actanext.cdm","version":2}'),
 content_sha ax.sha NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(office_id,act_id,revision_id), UNIQUE(office_id,act_id,ordinal),
 UNIQUE(office_id,act_id,revision_id,ordinal), UNIQUE(office_id,act_id,revision_id,content_sha),
 FOREIGN KEY(office_id,act_id) REFERENCES acts,
 FOREIGN KEY(office_id,author_id) REFERENCES members,
 FOREIGN KEY(office_id,template_version_id) REFERENCES template_versions);
-- The first act and its first revision are inserted atomically. No temporarily visible draft with null head.
ALTER TABLE acts ADD CONSTRAINT head_exists FOREIGN KEY(office_id,act_id,head_id,head_no)
 REFERENCES revisions(office_id,act_id,revision_id,ordinal) DEFERRABLE INITIALLY DEFERRED;
CREATE TABLE revision_roles (
 office_id ax.key NOT NULL, act_id ax.key NOT NULL, revision_id ax.key NOT NULL,
 role_id ax.key NOT NULL, role_key ax.key NOT NULL, party_version_id ax.key NOT NULL,
 capacity ax.key NOT NULL, represents_role_id ax.key, mandate_version_id ax.key, CHECK(represents_role_id IS DISTINCT FROM role_id),
 PRIMARY KEY(office_id,act_id,revision_id,role_id),
 FOREIGN KEY(office_id,act_id,revision_id) REFERENCES revisions,
 FOREIGN KEY(office_id,party_version_id) REFERENCES party_versions,
 FOREIGN KEY(office_id,act_id,revision_id,represents_role_id) REFERENCES revision_roles DEFERRABLE INITIALLY DEFERRED);
CREATE TABLE revision_assets (
 office_id ax.key NOT NULL, act_id ax.key NOT NULL, revision_id ax.key NOT NULL, asset_version_id ax.key NOT NULL,
 PRIMARY KEY(office_id,act_id,revision_id,asset_version_id), FOREIGN KEY(office_id,act_id,revision_id) REFERENCES revisions,
 FOREIGN KEY(office_id,asset_version_id) REFERENCES asset_versions);
CREATE TABLE reviews (
 office_id ax.key NOT NULL, act_id ax.key NOT NULL, revision_id ax.key NOT NULL, review_id ax.key NOT NULL,
 content_sha ax.sha NOT NULL, reviewer_id ax.key NOT NULL, decision text NOT NULL CHECK(decision IN ('approve','return')),
 rules_sha ax.sha NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(office_id,act_id,revision_id,review_id), UNIQUE(office_id,act_id,revision_id,review_id,decision),
 FOREIGN KEY(office_id,act_id,revision_id,content_sha) REFERENCES revisions(office_id,act_id,revision_id,content_sha),
 FOREIGN KEY(office_id,reviewer_id) REFERENCES members);
CREATE TABLE render_jobs (
 office_id ax.key NOT NULL, job_id ax.key NOT NULL, act_id ax.key NOT NULL, revision_id ax.key NOT NULL,
 content_sha ax.sha NOT NULL, review_id ax.key, decision text CHECK(decision='approve'),
 layout_version_id ax.key NOT NULL, renderer_sha ax.sha NOT NULL, context_sha ax.sha NOT NULL,
 locale_key text NOT NULL CHECK(locale_key IN ('ar','fr','ar+fr')), format text NOT NULL CHECK(format IN ('pdf','pdfa-3b','docx')),
 purpose text NOT NULL CHECK(purpose IN ('draft','review','final')),
 CHECK(purpose<>'final' OR (review_id IS NOT NULL AND decision IS NOT NULL AND format='pdfa-3b')),
 CHECK((review_id IS NULL)=(decision IS NULL)),
 PRIMARY KEY(office_id,job_id), UNIQUE(office_id,context_sha),
 FOREIGN KEY(office_id,act_id,revision_id,content_sha) REFERENCES revisions(office_id,act_id,revision_id,content_sha),
 FOREIGN KEY(office_id,act_id,revision_id,review_id,decision) REFERENCES reviews(office_id,act_id,revision_id,review_id,decision),
 FOREIGN KEY(office_id,layout_version_id) REFERENCES layout_versions);
CREATE TABLE artifacts (
 office_id ax.key NOT NULL, artifact_id ax.key NOT NULL, job_id ax.key NOT NULL,
 blob_ref text NOT NULL, bytes_sha ax.sha NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(office_id,artifact_id), UNIQUE(office_id,job_id), FOREIGN KEY(office_id,job_id) REFERENCES render_jobs);
CREATE TABLE rule_versions (
 office_id ax.key NOT NULL REFERENCES offices, rules_id ax.key NOT NULL, legal_ref text NOT NULL,
 valid_from date NOT NULL, valid_to date, rule_sha ax.sha NOT NULL, CHECK(valid_to IS NULL OR valid_to>valid_from),
 PRIMARY KEY(office_id,rules_id));
CREATE TABLE quotes (
 office_id ax.key NOT NULL, quote_id ax.key NOT NULL, act_id ax.key NOT NULL, revision_id ax.key NOT NULL,
 content_sha ax.sha NOT NULL, rules_id ax.key NOT NULL, effective_date date NOT NULL, quote_sha ax.sha NOT NULL,
 subtotal ax.minor NOT NULL,total ax.minor, missing text[] NOT NULL,
 breakdown jsonb NOT NULL CHECK(jsonb_typeof(breakdown)='array'),
 CHECK((cardinality(missing)>0 AND total IS NULL) OR (cardinality(missing)=0 AND total IS NOT NULL)),
 PRIMARY KEY(office_id,quote_id), UNIQUE(office_id,quote_id,total),
 FOREIGN KEY(office_id,act_id,revision_id,content_sha) REFERENCES revisions(office_id,act_id,revision_id,content_sha),
 FOREIGN KEY(office_id,rules_id) REFERENCES rule_versions);
CREATE TABLE postings (
 office_id ax.key NOT NULL, quote_id ax.key NOT NULL, posted_by ax.key NOT NULL, total ax.minor NOT NULL,
 posted_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(office_id,quote_id),
 FOREIGN KEY(office_id,quote_id,total) REFERENCES quotes(office_id,quote_id,total), FOREIGN KEY(office_id,posted_by) REFERENCES members);
CREATE TABLE payments (
 office_id ax.key NOT NULL, payment_id ax.key NOT NULL, quote_id ax.key NOT NULL,
 method text NOT NULL CHECK(method IN ('cash','cheque','transfer')), amount ax.minor NOT NULL CHECK(amount>0),
 instrument_key text, state text NOT NULL CHECK(state IN ('pending','cleared','rejected','reversed')),
 state_version int NOT NULL CHECK (state_version>0), CHECK(method='cash' OR instrument_key IS NOT NULL),
 PRIMARY KEY(office_id,payment_id), UNIQUE(office_id,method,instrument_key), FOREIGN KEY(office_id,quote_id) REFERENCES postings);
CREATE TABLE payment_events (
 office_id ax.key NOT NULL, payment_id ax.key NOT NULL, seq int NOT NULL CHECK(seq>0),
 action ax.key NOT NULL, delta bigint NOT NULL, actor_id ax.key NOT NULL, occurred_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(office_id,payment_id,seq), FOREIGN KEY(office_id,payment_id) REFERENCES payments,
 FOREIGN KEY(office_id,actor_id) REFERENCES members);
CREATE TABLE filings (
 office_id ax.key NOT NULL, filing_id ax.key NOT NULL, act_id ax.key NOT NULL, revision_id ax.key NOT NULL,
 channel ax.key NOT NULL, state ax.key NOT NULL, evidence_ref text, created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(office_id,filing_id), FOREIGN KEY(office_id,act_id,revision_id) REFERENCES revisions);
CREATE TABLE receipts (
 office_id ax.key NOT NULL, actor_id ax.key NOT NULL, request_key ax.key NOT NULL,
 intent_sha ax.sha NOT NULL, status_code int NOT NULL CHECK(status_code BETWEEN 200 AND 299),
 safe_response jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(office_id,actor_id,request_key), FOREIGN KEY (office_id,actor_id) REFERENCES members);
CREATE TABLE audit_events (
 office_id ax.key NOT NULL,event_id ax.key NOT NULL, actor_id ax.key NOT NULL, aggregate_id ax.key NOT NULL,
 action ax.key NOT NULL, change_sha ax.sha NOT NULL, recorded_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(office_id,event_id), FOREIGN KEY(office_id,actor_id) REFERENCES members);
CREATE INDEX audit_by_resource ON audit_events(office_id,aggregate_id,recorded_at DESC);
CREATE TABLE outbox (
 office_id ax.key NOT NULL, event_id ax.key NOT NULL, event_kind ax.key NOT NULL, payload_ref text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(), delivered_at timestamptz,
 PRIMARY KEY(office_id,event_id), FOREIGN KEY(office_id,event_id) REFERENCES audit_events);
CREATE INDEX outbox_pending ON outbox(office_id,created_at) WHERE delivered_at IS NULL;

CREATE FUNCTION immutable_data() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'APPEND_ONLY: %',TG_TABLE_NAME; END; $$;
CREATE FUNCTION review_separation() RETURNS trigger LANGUAGE plpgsql SET search_path=ax,pg_catalog AS $$
BEGIN
 IF NEW.decision='approve' AND EXISTS(SELECT 1 FROM revisions r WHERE r.office_id=NEW.office_id AND r.act_id=NEW.act_id AND r.revision_id=NEW.revision_id AND r.author_id=NEW.reviewer_id)
 THEN RAISE EXCEPTION 'SEPARATION_REQUIRED'; END IF;
 RETURN NEW;
END; $$;
CREATE TRIGGER separate_author BEFORE INSERT ON reviews FOR EACH ROW EXECUTE FUNCTION review_separation();
CREATE FUNCTION check_forward() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF NEW.head_id IS DISTINCT FROM OLD.head_id AND NEW.head_no<>OLD.head_no+1 THEN RAISE EXCEPTION 'HEAD_MUST_ADVANCE'; END IF;
 IF NEW.head_id IS NOT DISTINCT FROM OLD.head_id AND NEW.head_no<>OLD.head_no THEN RAISE EXCEPTION 'INCONSISTENT_HEAD'; END IF;
 RETURN NEW;
END; $$;
CREATE TRIGGER forward_only BEFORE UPDATE ON acts FOR EACH ROW EXECUTE FUNCTION check_forward();
DO $$
DECLARE t text;
BEGIN
 FOREACH t IN ARRAY ARRAY['type_versions','party_versions','asset_versions','template_versions','clause_versions','layout_versions','revisions','revision_roles','revision_assets','reviews','render_jobs','artifacts','rule_versions','quotes','postings','payment_events','receipts','audit_events'] LOOP
 EXECUTE format('CREATE TRIGGER append_only BEFORE UPDATE OR DELETE ON ax.%I FOR EACH ROW EXECUTE FUNCTION ax.immutable_data()',t);
 END LOOP;
 -- Only a trusted service sets the office after authentication in a transaction.
 -- RLS is additional containment, NOT authentication or a file-level ACL.
 FOR t IN SELECT tablename FROM pg_tables WHERE schemaname='ax' LOOP
 EXECUTE format('ALTER TABLE ax.%I ENABLE ROW LEVEL SECURITY',t);
 EXECUTE format('ALTER TABLE ax.%I FORCE ROW LEVEL SECURITY',t);
 EXECUTE format('CREATE POLICY office_filter ON ax.%I USING (office_id = nullif(current_setting(''ax.office'',true),'''')) WITH CHECK (office_id = nullif(current_setting(''ax.office'',true),''''))',t);
 END LOOP;
END; $$;
COMMIT;
