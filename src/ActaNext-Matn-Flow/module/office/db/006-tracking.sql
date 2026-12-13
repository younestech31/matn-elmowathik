-- AXL/1. Only in a new training lab, before seed. Reuse the empty, already
-- tenant-scoped filings relation. Never alter a production registration system.
BEGIN;
SET LOCAL search_path=ax,pg_catalog;
ALTER TABLE filings ENABLE ROW LEVEL SECURITY;
ALTER TABLE filings FORCE ROW LEVEL SECURITY;
ALTER TABLE filings
 ADD COLUMN seq integer NOT NULL CHECK(seq BETWEEN 1 AND 240),
 ADD COLUMN actor_id ax.key NOT NULL,
 ADD COLUMN command_id ax.key NOT NULL,
 ADD COLUMN event_id ax.key NOT NULL,
 ADD COLUMN entry_sha ax.sha NOT NULL,
 ADD COLUMN payload jsonb NOT NULL,
 ADD FOREIGN KEY(office_id,actor_id) REFERENCES members,
 ADD FOREIGN KEY(office_id,command_id) REFERENCES receipts(office_id,command_id) DEFERRABLE INITIALLY DEFERRED,
 ADD FOREIGN KEY(office_id,event_id) REFERENCES audit_events,
 ADD UNIQUE(office_id,event_id), ADD UNIQUE(office_id,command_id), ADD UNIQUE(office_id,entry_sha),
 ADD UNIQUE(office_id,act_id,seq), ADD UNIQUE(office_id,evidence_ref),
 ADD CHECK(channel IN ('registration','chahr','press','nrg','fiscal')),
 ADD CHECK(state IN ('open','file','returned','record','draft','correct','verify','withdraw')),
 ADD CHECK((evidence_ref IS NOT NULL)=(state IN ('file','record','draft'))),
 ADD CHECK(length(evidence_ref)<=30 AND evidence_ref ~ '^SIM-[A-Z0-9]{2,8}(-[A-Z0-9]{1,12}){1,3}$'),
 ADD CHECK((jsonb_typeof(payload)='object' AND payload->>'schema'='AXL-EVENT/1' AND
  payload->>'act'=act_id AND payload->>'office'=office_id AND (payload->>'seq')::int=seq AND
  payload->>'id'=filing_id AND payload->>'action'=state AND payload->>'track'=channel AND
  payload->>'command'=command_id AND payload->>'by'=actor_id AND payload->>'sha'=entry_sha AND
  payload->>'sourceSha' ~ '^[a-f0-9]{64}$' AND (payload->>'at')::timestamptz=created_at AND
  jsonb_typeof(payload->'data')='object' AND payload->'data'->>'ref' IS NOT DISTINCT FROM evidence_ref) IS TRUE);
CREATE TRIGGER filings_append_only BEFORE UPDATE OR DELETE ON filings FOR EACH ROW EXECUTE FUNCTION immutable_data();
CREATE FUNCTION check_filing() RETURNS trigger LANGUAGE plpgsql SET search_path=ax,pg_catalog AS $$
DECLARE
 prev text; prior filings%ROWTYPE; origin filings%ROWTYPE; latest money_journal%ROWTYPE;
 fileid text; approved text; recordver integer; locked boolean;
BEGIN
 SELECT a.dossier_id,a.editorial_state,a.state_version,d.archived INTO STRICT fileid,approved,recordver,locked
 FROM acts a JOIN dossiers d USING (office_id,dossier_id) WHERE a.office_id=NEW.office_id AND a.act_id=NEW.act_id
 AND a.head_id=NEW.revision_id FOR UPDATE OF d;
 IF locked OR NOT EXISTS(SELECT 1 FROM ax_auth.identities i JOIN assignments s USING(office_id,member_id)
 WHERE i.office_id=NEW.office_id AND i.member_id=NEW.actor_id AND s.dossier_id=fileid
 AND i.duty=NEW.payload->>'duty' AND i.duty=CASE WHEN NEW.state IN ('verify','correct','withdraw') THEN 'reviewer' ELSE 'writer' END)
 THEN RAISE EXCEPTION 'FILING_SCOPE'; END IF;
 IF NOT EXISTS(SELECT 1 FROM audit_events e WHERE e.office_id=NEW.office_id AND e.actor_id=NEW.actor_id
  AND e.event_id=NEW.event_id AND e.aggregate_id=fileid AND e.action='FilingRecorded'
  AND e.details->'data'->>'command'=NEW.command_id AND e.details->'data'->>'entrySha'=NEW.entry_sha)
 THEN RAISE EXCEPTION 'FILING_AUDIT'; END IF;
 IF NEW.seq>1 THEN
  SELECT * INTO STRICT prior FROM filings WHERE office_id=NEW.office_id AND act_id=NEW.act_id AND seq=NEW.seq-1;
  prev=prior.entry_sha;
  IF prior.created_at>NEW.created_at THEN RAISE EXCEPTION 'FILING_TIME'; END IF;
 END IF;
 IF prev IS DISTINCT FROM NEW.payload->>'previous' OR ((prev IS NULL OR prior.state='withdraw') IS DISTINCT FROM (NEW.state='open'))
 THEN RAISE EXCEPTION 'FILING_CHAIN'; END IF;
 IF NEW.state='withdraw' THEN RETURN NEW; END IF;
 IF NEW.state='open' THEN origin=NEW;
 ELSE SELECT * INTO STRICT origin FROM filings WHERE office_id=NEW.office_id AND act_id=NEW.act_id
  AND state='open' ORDER BY seq DESC LIMIT 1;
 END IF;
 SELECT * INTO STRICT latest FROM money_journal WHERE office_id=NEW.office_id AND act_id=NEW.act_id ORDER BY seq DESC LIMIT 1;
 IF approved<>'approved' OR origin.revision_id<>NEW.revision_id
 OR (origin.payload->'origin'->>'version')::int IS DISTINCT FROM recordver
 OR origin.payload->'origin'->'ledger'->>'tip' IS DISTINCT FROM latest.event_sha
 OR origin.payload->>'sourceSha' IS DISTINCT FROM NEW.payload->>'sourceSha'
 OR NOT EXISTS(SELECT 1 FROM postings q WHERE q.office_id=NEW.office_id AND q.act_id=NEW.act_id AND q.total>0
  AND q.total=(SELECT sum(p.amount) FROM payments p WHERE p.office_id=q.office_id AND p.quote_id=q.quote_id AND p.state='cleared')
  AND NOT EXISTS(SELECT 1 FROM payments p WHERE p.office_id=q.office_id AND p.quote_id=q.quote_id AND p.state='pending'))
 THEN RAISE EXCEPTION 'FILING_BASIS'; END IF;
 RETURN NEW;
END; $$;
CREATE TRIGGER filings_consistent BEFORE INSERT ON filings FOR EACH ROW EXECUTE FUNCTION check_filing();
REVOKE ALL ON filings FROM ax_limited;
GRANT SELECT,INSERT ON filings TO ax_limited;
COMMIT;
