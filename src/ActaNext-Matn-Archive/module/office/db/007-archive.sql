-- AXR/1. Only for the new isolated training database; never edit an existing office.
BEGIN;
SET LOCAL search_path=ax,pg_catalog;
CREATE TABLE scan_docs(
 office_id ax.key NOT NULL,dossier_id ax.key NOT NULL,paper_id ax.key NOT NULL,
 raw_sha ax.sha NOT NULL,meta jsonb NOT NULL,contents bytea NOT NULL,
 PRIMARY KEY(office_id,paper_id),UNIQUE(office_id,dossier_id,paper_id),UNIQUE(office_id,dossier_id,raw_sha),
 FOREIGN KEY(office_id,dossier_id) REFERENCES dossiers,
 CHECK(octet_length(contents) BETWEEN 40 AND 4000000 AND encode(sha256(contents),'hex')=raw_sha),
 CHECK((jsonb_typeof(meta)='object' AND meta->>'schema'='AXR-DOC/1' AND meta->>'office'=office_id
  AND meta->>'folder'=dossier_id AND meta->>'id'=paper_id AND meta->>'sha'=raw_sha
  AND (meta->>'bytes')::int=octet_length(contents) AND meta->>'type' IN('jpg','pdf','png')) IS TRUE)
);
CREATE TABLE scan_log(
 office_id ax.key NOT NULL,paper_id ax.key NOT NULL,seq integer NOT NULL CHECK(seq BETWEEN 1 AND 52),
 audit_id ax.key NOT NULL,entry_sha ax.sha NOT NULL,body jsonb NOT NULL,
 PRIMARY KEY(office_id,paper_id,seq),UNIQUE(office_id,audit_id),UNIQUE(office_id,entry_sha),
 FOREIGN KEY(office_id,paper_id) REFERENCES scan_docs,FOREIGN KEY(office_id,audit_id) REFERENCES audit_events,
 CHECK((body->>'sha'=entry_sha AND (body->>'seq')::int=seq AND (seq=1)=(body->>'op'='add')
 AND (body->>'role') IN ('writer','reviewer','worker') AND jsonb_typeof(body->'data')='object') IS TRUE)
);
CREATE UNIQUE INDEX scan_commands ON scan_log(office_id,(body->>'command'));
CREATE TABLE scan_previews(
 office_id ax.key NOT NULL,paper_id ax.key NOT NULL,seq integer NOT NULL,pictures jsonb NOT NULL,
 PRIMARY KEY(office_id,paper_id,seq),FOREIGN KEY (office_id,paper_id,seq) REFERENCES scan_log,
 CHECK(jsonb_typeof(pictures)='array' AND jsonb_array_length(pictures) BETWEEN 1 AND 5 AND octet_length(pictures::text)<4300000)
);
CREATE TABLE scan_jobs(
 office_id ax.key NOT NULL,paper_id ax.key NOT NULL,seq integer NOT NULL,member_id ax.key NOT NULL,
 phase text NOT NULL CHECK(phase IN ('waiting','running','completed','failed','cancelled')),
 attempts int NOT NULL DEFAULT 0 CHECK(attempts BETWEEN 0 AND 3),started timestamptz,
 ticket bigint GENERATED ALWAYS AS IDENTITY,PRIMARY KEY(office_id,paper_id,seq),
 FOREIGN KEY(office_id,paper_id,seq) REFERENCES scan_log,FOREIGN KEY(office_id,member_id) REFERENCES members,
 CHECK(phase<>'running' OR started IS NOT NULL AND attempts>0)
);
CREATE INDEX scan_lease ON scan_jobs(office_id,ticket) WHERE phase IN('waiting','running');
-- Rebuildable search projection, not the source of approvals. Precomputed unicode trigrams
-- avoid changes between libc locales and support Arabic substring matching with GIN.
CREATE TABLE scan_index(
 office_id ax.key NOT NULL,paper_id ax.key NOT NULL,seq integer NOT NULL,read_seq integer,
 card jsonb NOT NULL,texts jsonb NOT NULL,grams text[] NOT NULL,
 PRIMARY KEY(office_id,paper_id),FOREIGN KEY(office_id,paper_id,seq) REFERENCES scan_log,
 FOREIGN KEY(office_id,paper_id,read_seq) REFERENCES scan_previews,
 CHECK((card->>'id'=paper_id AND card->>'office'=office_id AND (card->>'n')::int=seq
 AND jsonb_typeof(texts)='array' AND (card->>'state'<>'held' OR texts='[]'::jsonb AND cardinality(grams)=0)) IS TRUE)
);
CREATE INDEX scan_terms_gin ON scan_index USING gin(grams);
CREATE FUNCTION scan_link() RETURNS trigger LANGUAGE plpgsql SET search_path=ax,pg_catalog AS $$
DECLARE prior text; own text; prev_time text; actor text; role_name text; action text;
BEGIN
 SELECT dossier_id INTO STRICT own FROM scan_docs WHERE office_id=NEW.office_id AND paper_id=NEW.paper_id;
 PERFORM 1 FROM dossiers WHERE office_id=NEW.office_id AND dossier_id=own FOR UPDATE;
 SELECT e.actor_id,e.action INTO STRICT actor,action FROM audit_events e WHERE e.office_id=NEW.office_id AND e.event_id=NEW.audit_id
 AND e.aggregate_id=own AND e.details->'data'->>'paper'=NEW.paper_id AND e.details->'data'->>'entry'=NEW.entry_sha
 AND e.details->'data'->>'step'=NEW.body->>'op';
 IF NEW.seq>1 THEN
  SELECT entry_sha,body->>'at' INTO STRICT prior,prev_time FROM scan_log WHERE office_id=NEW.office_id AND paper_id=NEW.paper_id AND seq=NEW.seq-1;
 END IF;
 IF prior IS DISTINCT FROM NEW.body->>'prev' OR prev_time>NEW.body->>'at' THEN RAISE EXCEPTION 'AXR_CHAIN';END IF;
 IF NEW.body->>'role'='worker' THEN
  IF NEW.body->>'by'<>'engine' OR NEW.body->>'op' NOT IN('fail','read') OR action NOT IN('OcrCompleted','OcrFailed') OR
     NOT EXISTS(SELECT 1 FROM scan_jobs j WHERE j.office_id=NEW.office_id AND j.paper_id=NEW.paper_id AND j.seq=NEW.seq-1 AND j.phase='running' AND j.member_id=actor)
  THEN RAISE EXCEPTION 'AXR_JOB'; END IF;
 ELSE
  SELECT i.duty INTO STRICT role_name FROM ax_auth.identities i JOIN assignments f USING(office_id,member_id)
  WHERE i.office_id=NEW.office_id AND i.member_id=actor AND f.dossier_id=own;
  IF role_name IS DISTINCT FROM NEW.body->>'role' OR actor IS DISTINCT FROM NEW.body->>'by' OR action<>'ArchiveEntry'
   OR NOT EXISTS(SELECT 1 FROM audit_events WHERE office_id=NEW.office_id AND event_id=NEW.audit_id AND details->'data'->>'command'=NEW.body->>'command') THEN RAISE EXCEPTION 'AXR_LINK'; END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER scan_prev BEFORE INSERT ON scan_log FOR EACH ROW EXECUTE FUNCTION scan_link();
DO $$DECLARE t text;BEGIN
 FOREACH t IN ARRAY ARRAY['scan_docs','scan_log','scan_previews','scan_jobs','scan_index'] LOOP
  EXECUTE format('ALTER TABLE ax.%I ENABLE ROW LEVEL SECURITY',t);
  EXECUTE format('ALTER TABLE ax.%I FORCE ROW LEVEL SECURITY',t);
  EXECUTE format('CREATE POLICY office_filter ON ax.%I USING(office_id=nullif(current_setting(''ax.office'',true),'''')) WITH CHECK(office_id=nullif(current_setting(''ax.office'',true),''''))',t);
  IF t IN ('scan_docs','scan_log','scan_previews') THEN
   EXECUTE format('CREATE TRIGGER freeze_row BEFORE UPDATE OR DELETE ON ax.%I FOR EACH ROW EXECUTE FUNCTION immutable_data()',t);
  END IF;
 END LOOP;
END $$;
-- SELECT FOR UPDATE in scan_link runs under the inserting user; take a dossier lock instead of granting updates on originals.
GRANT SELECT,INSERT ON scan_docs,scan_log,scan_previews,scan_index,scan_jobs TO ax_limited;
GRANT UPDATE ON scan_index,scan_jobs TO ax_limited;
GRANT USAGE, SELECT ON SEQUENCE scan_jobs_ticket_seq TO ax_limited;
COMMIT;
