-- AXF/1 · isolated training database only. Append a validated journal row under the
-- dossier lock. Its constrained relational projections are produced in this transaction.
BEGIN;
SET LOCAL search_path=ax,pg_catalog;
ALTER TABLE rule_versions ADD COLUMN spec jsonb NOT NULL,
 ADD COLUMN scheme text NOT NULL CHECK(scheme IN ('study','lab')),
 ADD COLUMN type_version_id ax.key NOT NULL, ADD FOREIGN KEY(office_id,type_version_id) REFERENCES type_versions,
 ALTER COLUMN valid_to SET NOT NULL,
 ADD CHECK ((jsonb_typeof(spec)='object' AND spec->>'id'=rules_id AND spec->>'reference'=legal_ref
 AND spec->>'scope'='training-only' AND spec->>'typeId'=type_version_id AND spec->>'scheme'=scheme
 AND (spec->>'validFrom')::date=valid_from AND (spec->>'validTo')::date=valid_to) IS TRUE);
CREATE FUNCTION guard_periods() RETURNS trigger LANGUAGE plpgsql SET search_path=ax,pg_catalog AS $$
BEGIN
 PERFORM pg_advisory_xact_lock(hashtextextended(NEW.office_id||':'||NEW.type_version_id||':'||NEW.scheme,91));
 IF EXISTS(SELECT 1 FROM rule_versions WHERE office_id=NEW.office_id AND type_version_id=NEW.type_version_id AND scheme=NEW.scheme AND valid_from<NEW.valid_to AND valid_to>NEW.valid_from)
 THEN RAISE EXCEPTION 'RULE_OVERLAP'; END IF;
 RETURN NEW;
END; $$;
CREATE TRIGGER exclusive_periods BEFORE INSERT ON rule_versions FOR EACH ROW EXECUTE FUNCTION guard_periods();
CREATE TABLE money_journal(
 office_id ax.key NOT NULL, act_id ax.key NOT NULL, seq integer NOT NULL CHECK(seq>0),
 movement_id ax.key NOT NULL,actor_id ax.key NOT NULL, command_id ax.key NOT NULL, event_id ax.key NOT NULL,
 kind text NOT NULL CHECK(kind IN ('quote','post','pay','settle','reject','reverse')),
 event_sha ax.sha NOT NULL, payload jsonb NOT NULL, recorded_at timestamptz NOT NULL,
 PRIMARY KEY(office_id,act_id,seq), UNIQUE(office_id,movement_id), UNIQUE(office_id,event_sha),
 UNIQUE(office_id,command_id), UNIQUE(office_id,event_id),
 FOREIGN KEY(office_id,act_id) REFERENCES acts, FOREIGN KEY(office_id,actor_id) REFERENCES members,
 FOREIGN KEY(office_id,event_id) REFERENCES audit_events,
 FOREIGN KEY(office_id,command_id) REFERENCES receipts(office_id,command_id) DEFERRABLE INITIALLY DEFERRED,
 CHECK((jsonb_typeof(payload)='object' AND payload->>'office'=office_id AND payload->>'actId'=act_id
  AND payload->>'id'=movement_id AND (payload->>'seq')::int=seq AND payload->>'sha'=event_sha
  AND payload->>'kind'=kind AND payload->>'by'=actor_id AND payload->>'command'=command_id
  AND (payload->>'at')::timestamptz=recorded_at AND jsonb_typeof(payload->'data')='object') IS TRUE)
);
ALTER TABLE money_journal ENABLE ROW LEVEL SECURITY;
ALTER TABLE money_journal FORCE ROW LEVEL SECURITY;
CREATE POLICY office_filter ON money_journal USING(office_id=nullif(current_setting('ax.office',true),'')) WITH CHECK(office_id=nullif(current_setting('ax.office',true),''));
CREATE TRIGGER append_only BEFORE UPDATE OR DELETE ON money_journal FOR EACH ROW EXECUTE FUNCTION immutable_data();
ALTER TABLE quotes ADD COLUMN basis ax.minor NOT NULL CHECK(basis>0),
 ADD COLUMN office_amount ax.minor NOT NULL, ADD COLUMN third_amount ax.minor NOT NULL,
 ADD CHECK (office_amount+third_amount=subtotal AND (total IS NULL OR total=subtotal)),
 ADD UNIQUE(office_id,act_id,quote_id),
 ADD FOREIGN KEY(office_id,quote_id) REFERENCES money_journal(office_id,movement_id);
ALTER TABLE postings ADD COLUMN act_id ax.key NOT NULL, ADD UNIQUE(office_id,act_id),
 ADD COLUMN movement_id ax.key NOT NULL, ADD UNIQUE(office_id,movement_id),
 ADD FOREIGN KEY(office_id,movement_id) REFERENCES money_journal(office_id,movement_id),
 ADD FOREIGN KEY(office_id,act_id,quote_id) REFERENCES quotes(office_id,act_id,quote_id), ADD CHECK(total>0);
ALTER TABLE payments ADD COLUMN due date, ADD COLUMN office_amount ax.minor NOT NULL, ADD COLUMN third_amount ax.minor NOT NULL,
 ADD CHECK(office_amount+third_amount=amount AND (method='cheque')=(due IS NOT NULL)
 AND (method='cash')=(instrument_key IS NULL) AND (method<>'cash' OR state IN ('cleared','reversed'))),
 ADD CHECK(instrument_key ~ '^[A-Z0-9][A-Z0-9./-]{1,38}[A-Z0-9]$'),
 ADD FOREIGN KEY(office_id,payment_id) REFERENCES money_journal(office_id,movement_id);
CREATE INDEX cleared_by_date ON payment_events(office_id,occurred_at) WHERE delta<>0;
CREATE INDEX payments_for_quote ON payments(office_id,quote_id);
CREATE INDEX due_dates ON payments(office_id,due) WHERE state='pending';
ALTER TABLE payment_events ADD COLUMN movement_id ax.key NOT NULL, ADD UNIQUE(office_id,movement_id),
 ADD FOREIGN KEY(office_id,movement_id) REFERENCES money_journal(office_id,movement_id),
 ADD COLUMN slip text, ADD UNIQUE(office_id,slip), ADD COLUMN against text,
 ADD FOREIGN KEY(office_id,against) REFERENCES payment_events(office_id,slip),
 ADD COLUMN reason text, ADD COLUMN evidence_ref text,
 ADD CHECK ((delta<>0)=(slip IS NOT NULL) AND (action='reverse')=(against IS NOT NULL)
 AND (action IN ('reject','reverse'))=(reason IS NOT NULL) AND (action<>'pay')=(evidence_ref IS NOT NULL)
 AND (reason IS NULL OR length(trim(reason)) BETWEEN 4 AND 180));
-- Projection tables are not a second write API. No elevated SECURITY DEFINER functions.
CREATE FUNCTION projection_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN IF pg_trigger_depth()<>2 THEN RAISE EXCEPTION 'MONEY_PROJECTION_ONLY'; END IF; RETURN NEW; END $$;
DO $$ DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['payments','payment_events','quotes','postings'] LOOP
  EXECUTE format('CREATE TRIGGER projection_only BEFORE INSERT ON ax.%I FOR EACH ROW EXECUTE FUNCTION ax.projection_guard()',t);
 END LOOP;
END $$;
CREATE TRIGGER version_only BEFORE UPDATE ON payments FOR EACH ROW EXECUTE FUNCTION projection_guard();
CREATE TRIGGER retain_payment BEFORE DELETE ON payments FOR EACH ROW EXECUTE FUNCTION immutable_data();
CREATE FUNCTION project_money() RETURNS trigger LANGUAGE plpgsql SET search_path=ax,pg_catalog AS $$
DECLARE
 o text:=NEW.office_id; a text:=NEW.act_id; k text:=NEW.kind; d jsonb:=NEW.payload->'data';
 c jsonb:=d->'calculation'; q text:=d->>'quoteId'; pid text:=d->>'paymentId'; amt bigint:=(d->>'amountMinor')::bigint;
 past payments%ROWTYPE; current_quote quotes%ROWTYPE; prev text; remaining bigint; bank bigint;
BEGIN
 IF NEW.seq>1 THEN SELECT event_sha INTO STRICT prev FROM money_journal WHERE office_id=o AND act_id=a AND seq=NEW.seq-1; END IF;
 IF prev IS DISTINCT FROM NEW.payload->>'previous' OR NOT EXISTS(
   SELECT 1 FROM ax_auth.identities WHERE office_id=o AND member_id=NEW.actor_id AND duty=NEW.payload->>'role'
   AND duty=(CASE WHEN k='reverse' THEN 'reviewer' ELSE 'writer' END))
 THEN RAISE EXCEPTION 'MONEY_CHAIN_OR_ROLE'; END IF;
 IF k='quote' THEN
  IF q IS DISTINCT FROM NEW.movement_id OR NOT EXISTS(
   SELECT 1 FROM acts h JOIN dossiers f USING(office_id,dossier_id) JOIN rule_versions r USING(office_id,type_version_id)
    WHERE h.office_id=o AND h.act_id=a AND h.head_id=c->>'revisionId' AND r.rules_id=c->>'rulesId' AND r.rule_sha=c->>'ruleSha'
    AND r.scheme=c->>'scheme' AND (c->>'effectiveDate')::date>=r.valid_from AND (c->>'effectiveDate')::date<r.valid_to)
  THEN RAISE EXCEPTION 'BAD_RULE_OR_REVISION'; END IF;
  INSERT INTO quotes VALUES(o,q,a,c->>'revisionId',c->>'contentSha256',c->>'rulesId',(c->>'effectiveDate')::date,d->>'quoteSha',
   (c->>'subtotalMinor')::bigint,(c->>'totalMinor')::bigint,ARRAY(SELECT jsonb_array_elements_text(c->'missing')),c->'lines',
   (c->>'basisMinor')::bigint,(c->>'officeMinor')::bigint,(c->>'thirdMinor')::bigint);
  RETURN NEW;
 END IF;
 SELECT * INTO STRICT current_quote FROM quotes WHERE office_id=o AND act_id=a AND quote_id=q;
 IF k='post' THEN
  IF current_quote.total IS NULL OR current_quote.quote_sha IS DISTINCT FROM d->>'quoteSha' OR NOT EXISTS(
   SELECT 1 FROM acts h JOIN rule_versions r USING(office_id) WHERE h.office_id=o AND h.act_id=a AND h.head_id=current_quote.revision_id
    AND r.rules_id=current_quote.rules_id AND r.scheme='lab') THEN RAISE EXCEPTION 'INVALID_POST'; END IF;
  INSERT INTO postings VALUES(o,q,NEW.actor_id,(d->>'totalMinor')::bigint,NEW.recorded_at,a,NEW.movement_id);
  RETURN NEW;
 END IF;
 PERFORM 1 FROM postings WHERE office_id=o AND act_id=a AND quote_id=q;
 IF NOT FOUND THEN RAISE EXCEPTION 'NO_POSTING'; END IF;
 IF k='pay' THEN
  SELECT current_quote.office_amount-COALESCE(sum(office_amount),0),current_quote.third_amount-COALESCE(sum(third_amount),0)
   INTO remaining,bank FROM payments WHERE office_id=o AND quote_id=q AND state IN ('pending','cleared');
  IF pid IS DISTINCT FROM NEW.movement_id OR amt>remaining+bank OR (d->>'officeMinor')::bigint<>least(amt,remaining)
   OR d->>'state' IS DISTINCT FROM (CASE WHEN d->>'method'='cash' THEN 'cleared' ELSE 'pending' END)
   OR (d->>'version')::int<>1 THEN RAISE EXCEPTION 'INVALID_ALLOCATION'; END IF;
  INSERT INTO payments VALUES(o,pid,q,d->>'method',amt,d->>'instrument',d->>'state',1,(d->>'due')::date,(d->>'officeMinor')::bigint,(d->>'thirdMinor')::bigint);
 ELSE
  SELECT * INTO STRICT past FROM payments WHERE office_id=o AND payment_id=pid AND quote_id=q;
  IF past.state_version+1<>(d->>'version')::int OR past.amount<>amt OR past.method<>d->>'method'
    OR past.state<>(CASE WHEN k='reverse' THEN 'cleared' ELSE 'pending' END)
    OR d->>'state'<>(CASE k WHEN 'settle' THEN 'cleared' WHEN 'reject' THEN 'rejected' ELSE 'reversed' END)
    OR (k='reverse' AND NOT EXISTS(SELECT 1 FROM payment_events WHERE office_id=o AND payment_id=pid AND slip=d->>'against' AND actor_id<>NEW.actor_id))
   THEN RAISE EXCEPTION 'INVALID_PAYMENT_TRANSITION'; END IF;
  UPDATE payments SET state=d->>'state',state_version=state_version+1 WHERE office_id=o AND payment_id=pid;
 END IF;
 IF (d->>'delta')::bigint IS DISTINCT FROM (CASE d->>'state' WHEN 'cleared' THEN amt WHEN 'reversed' THEN -amt ELSE 0 END)
  THEN RAISE EXCEPTION 'WRONG_SIGNED_AMOUNT'; END IF;
 INSERT INTO payment_events VALUES(o,pid,(d->>'version')::int,k,(d->>'delta')::bigint,NEW.actor_id,NEW.recorded_at,NEW.movement_id,
   d->>'receiptNo',d->>'against',d->>'reason',d->>'evidence');
 RETURN NEW;
END $$;
CREATE TRIGGER money_projection AFTER INSERT ON money_journal FOR EACH ROW EXECUTE FUNCTION project_money();
GRANT SELECT,INSERT ON money_journal TO ax_limited;
GRANT INSERT ON quotes,postings,payments,payment_events TO ax_limited;
GRANT UPDATE(state,state_version) ON payments TO ax_limited;
COMMIT;
