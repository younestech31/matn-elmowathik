-- Apply only after the design-kit kernel. Runtime role: ax_limited, NO owner or BYPASSRLS privileges.
BEGIN;
CREATE SCHEMA ax_auth;
CREATE TABLE ax_auth.identities (
 login text PRIMARY KEY, office_id ax.key NOT NULL, member_id ax.key NOT NULL,
 display_name text NOT NULL, duty text NOT NULL CHECK(duty IN ('writer','reviewer','intake','reader')),
 password_hash text, UNIQUE(office_id,member_id), FOREIGN KEY(office_id,member_id) REFERENCES ax.members);
CREATE TABLE ax_auth.sessions (secret_sha ax.sha PRIMARY KEY, login text NOT NULL REFERENCES ax_auth.identities(login), expires timestamptz NOT NULL);
CREATE TABLE ax_auth.throttle (bucket ax.sha PRIMARY KEY, count integer NOT NULL, until_at timestamptz NOT NULL);
SET LOCAL search_path=ax,pg_catalog;
ALTER TABLE dossiers ADD COLUMN form jsonb NOT NULL DEFAULT '{}', ADD COLUMN generation integer NOT NULL DEFAULT 1, ADD COLUMN updated_at timestamptz NOT NULL DEFAULT now(), ADD COLUMN archived boolean NOT NULL DEFAULT false;
CREATE INDEX dossier_last_update ON dossiers(office_id,updated_at DESC);
CREATE UNIQUE INDEX one_sale_per_file_for_pilot ON acts(office_id,dossier_id);
ALTER TABLE acts ADD COLUMN review_note text;
ALTER TABLE revisions ADD COLUMN summary text NOT NULL DEFAULT '',ADD COLUMN restored_from ax.key, ADD FOREIGN KEY(office_id,act_id,restored_from) REFERENCES revisions;
ALTER TABLE party_versions ADD COLUMN label text NOT NULL;
ALTER TABLE asset_versions ADD COLUMN record jsonb NOT NULL;
ALTER TABLE audit_events ADD COLUMN details jsonb NOT NULL DEFAULT '{}',ADD COLUMN serial_no bigint GENERATED ALWAYS AS IDENTITY, ADD COLUMN previous_sha ax.sha;
CREATE INDEX event_log ON audit_events(office_id,aggregate_id,serial_no DESC);
ALTER TABLE artifacts ADD COLUMN contents bytea NOT NULL;
CREATE TABLE assignments(
 office_id ax.key NOT NULL,dossier_id ax.key NOT NULL, member_id ax.key NOT NULL,
 PRIMARY KEY(office_id,dossier_id,member_id), FOREIGN KEY(office_id,dossier_id) REFERENCES dossiers,
 FOREIGN KEY(office_id,member_id) REFERENCES members);
CREATE TABLE counters(office_id ax.key REFERENCES offices,yr int,seq int NOT NULL,PRIMARY KEY(office_id,yr));
CREATE TABLE evidence(
 office_id ax.key NOT NULL,dossier_id ax.key NOT NULL, evidence_id ax.key NOT NULL,kind ax.key NOT NULL,
 label text NOT NULL, media text NOT NULL, sha ax.sha NOT NULL, contents bytea NOT NULL, issued_by ax.key NOT NULL,
 sample boolean NOT NULL,created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(office_id,dossier_id,evidence_id),FOREIGN KEY(office_id,dossier_id) REFERENCES dossiers,
 FOREIGN KEY(office_id,issued_by) REFERENCES members);
CREATE TABLE active_evidence(
 office_id ax.key NOT NULL,dossier_id ax.key NOT NULL,kind ax.key NOT NULL,evidence_id ax.key NOT NULL,
 PRIMARY KEY(office_id,dossier_id,kind),FOREIGN KEY(office_id,dossier_id,evidence_id) REFERENCES evidence);
CREATE TABLE comments (
 office_id ax.key NOT NULL,act_id ax.key NOT NULL, revision_id ax.key NOT NULL,comment_id ax.key NOT NULL,
 actor_id ax.key NOT NULL, clause_id ax.key,content text NOT NULL,created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(office_id,comment_id),FOREIGN KEY(office_id,act_id,revision_id) REFERENCES revisions,FOREIGN KEY(office_id,actor_id) REFERENCES members);
CREATE TABLE jobs(
 office_id ax.key NOT NULL,job_id ax.key NOT NULL, member_id ax.key NOT NULL, status text NOT NULL CHECK (status IN ('pending','running','done','failed')),
 attempts int NOT NULL DEFAULT 0, started timestamptz,created_at timestamptz NOT NULL DEFAULT now(), error_code text,
 PRIMARY KEY(office_id,job_id),FOREIGN KEY(office_id,job_id) REFERENCES render_jobs, FOREIGN KEY(office_id,member_id) REFERENCES members);
CREATE INDEX job_pending ON jobs(office_id,status,created_at);
CREATE TRIGGER preserve_comments BEFORE UPDATE OR DELETE ON comments FOR EACH ROW EXECUTE FUNCTION immutable_data();
CREATE TRIGGER preserve_evidence BEFORE UPDATE OR DELETE ON evidence FOR EACH ROW EXECUTE FUNCTION immutable_data();
DO $$ DECLARE t text; BEGIN
FOREACH t IN ARRAY ARRAY['assignments','counters','evidence','active_evidence','comments','jobs'] LOOP
 EXECUTE format('ALTER TABLE ax.%I ENABLE ROW LEVEL SECURITY',t);
 EXECUTE format('ALTER TABLE ax.%I FORCE ROW LEVEL SECURITY',t);
 EXECUTE format('CREATE POLICY office_filter ON ax.%I USING(office_id=nullif(current_setting(''ax.office'',true),'''')) WITH CHECK (office_id=nullif(current_setting(''ax.office'',true),''''))',t);
END LOOP; END $$;
GRANT USAGE ON SCHEMA ax, ax_auth TO ax_limited;
GRANT SELECT ON ax_auth.identities TO ax_limited;
GRANT SELECT,INSERT,DELETE ON ax_auth.sessions TO ax_limited;
GRANT SELECT,UPDATE,INSERT,DELETE ON ax_auth.throttle TO ax_limited;
GRANT SELECT ON ALL TABLES IN SCHEMA ax TO ax_limited;
GRANT INSERT ON dossiers,counters,assignments,party_versions,asset_versions,acts,revisions,revision_roles,revision_assets,comments,reviews,evidence,active_evidence,jobs,render_jobs,artifacts,receipts,audit_events,outbox TO ax_limited;
GRANT UPDATE ON dossiers,counters,acts,jobs,active_evidence,outbox TO ax_limited;
GRANT DELETE ON active_evidence,assignments TO ax_limited;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA ax TO ax_limited;
COMMIT;
