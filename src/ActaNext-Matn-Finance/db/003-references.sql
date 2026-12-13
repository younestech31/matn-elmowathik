-- Link the HTTP command to its safe receipt and, when present, the immutable business event.
BEGIN;
SET LOCAL search_path=ax,pg_catalog;
ALTER TABLE receipts ADD COLUMN command_id ax.key NOT NULL;
CREATE UNIQUE INDEX command_in_office ON receipts(office_id,command_id);
-- An active proof cannot point at a different evidence category by changing its slot.
ALTER TABLE evidence ADD CONSTRAINT evidence_by_kind UNIQUE(office_id,dossier_id,kind,evidence_id);
ALTER TABLE active_evidence ADD CONSTRAINT proof_kind_match FOREIGN KEY(office_id,dossier_id,kind,evidence_id) REFERENCES evidence(office_id,dossier_id,kind,evidence_id);
CREATE INDEX transaction_audit ON audit_events(office_id,(details->'data'->>'command'));
CREATE INDEX dossier_by_member ON assignments(office_id,member_id,dossier_id);
CREATE INDEX revisions_by_author ON revisions(office_id,act_id,author_id);
CREATE INDEX proof_slot ON active_evidence(office_id,dossier_id,evidence_id);
CREATE INDEX session_expiry ON ax_auth.sessions(expires);
COMMIT;
