-- V0.3 training profile. Apply only as part of the fresh, isolated lab installation.
BEGIN;
SET LOCAL search_path=ax,pg_catalog;
-- The append-only item journal is distinct from the dossier audit. A release is one journal entry.
CREATE TABLE studio_journal(
 office_id ax.key NOT NULL REFERENCES offices, item_id ax.key NOT NULL, seq int NOT NULL CHECK (seq>0),
 actor_id ax.key NOT NULL, command_id ax.key NOT NULL, state text NOT NULL CHECK(state IN ('draft','review','published')),
 kind text NOT NULL CHECK(kind IN ('clause','template')), release_id ax.key, event_sha ax.sha NOT NULL, payload jsonb NOT NULL,
 written_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(office_id,item_id,seq), UNIQUE(office_id,release_id), UNIQUE(office_id,event_sha),UNIQUE(office_id,command_id),
 FOREIGN KEY(office_id,actor_id) REFERENCES members,
 FOREIGN KEY(office_id,command_id) REFERENCES receipts(office_id,command_id) DEFERRABLE INITIALLY DEFERRED,
 CHECK ((state='published')=(release_id IS NOT NULL)),
 CHECK (jsonb_typeof(payload)='object' AND payload->>'id'=item_id AND (payload->>'seq')::int=seq
     AND payload->>'kind'=kind AND payload->>'state'=state AND payload->>'by'=actor_id AND payload->>'command'=command_id
     AND payload->>'eventSha'=event_sha AND (payload->>'releaseId') IS NOT DISTINCT FROM release_id)
);
CREATE INDEX studio_latest ON studio_journal(office_id,written_at DESC);
CREATE TABLE mandate_versions(
 office_id ax.key NOT NULL, act_id ax.key NOT NULL, mandate_version_id ax.key NOT NULL,
 agent_id ax.key NOT NULL, target_id ax.key NOT NULL, agent_party ax.key NOT NULL, target_party ax.key NOT NULL,
 PRIMARY KEY(office_id,act_id,mandate_version_id), UNIQUE(office_id,act_id,mandate_version_id,agent_id,target_id),
 FOREIGN KEY(office_id,act_id) REFERENCES acts,
 FOREIGN KEY(office_id,agent_party) REFERENCES party_versions,
 FOREIGN KEY(office_id,target_party) REFERENCES party_versions,
 CHECK(agent_id='agent.'||target_id AND target_id ~ '^(seller[2-5]?|buyer)$' AND target_party<>agent_party)
);
ALTER TABLE revision_roles ADD CONSTRAINT mandate_role_type CHECK(
 (capacity='representative' AND role_key IN ('agent','manager') AND represents_role_id IS NOT NULL AND mandate_version_id IS NOT NULL)
 OR (capacity IN ('self','other') AND role_key IN ('seller','buyer') AND represents_role_id IS NULL AND mandate_version_id IS NULL)),
 ADD UNIQUE(office_id,act_id,revision_id,role_id,mandate_version_id),
 ADD FOREIGN KEY(office_id,act_id,mandate_version_id,role_id,represents_role_id) REFERENCES mandate_versions(office_id,act_id,mandate_version_id,agent_id,target_id);
ALTER TABLE acts ADD UNIQUE(office_id,act_id,dossier_id);
CREATE TABLE mandate_checks(
 office_id ax.key NOT NULL,check_id ax.key NOT NULL,act_id ax.key NOT NULL,dossier_id ax.key NOT NULL,revision_id ax.key NOT NULL,
 generation integer NOT NULL CHECK(generation>0), agent_id ax.key NOT NULL, target_id ax.key NOT NULL, mandate_version_id ax.key NOT NULL,
 proof_id ax.key, register_id ax.key, verdict text NOT NULL CHECK(verdict IN ('verify','reject')),
 reviewer_id ax.key NOT NULL, reason text NOT NULL, sequence_no bigint GENERATED ALWAYS AS IDENTITY, created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(office_id,check_id),
 FOREIGN KEY(office_id,act_id,dossier_id) REFERENCES acts(office_id,act_id,dossier_id),
 FOREIGN KEY(office_id,act_id,revision_id,agent_id,mandate_version_id) REFERENCES revision_roles(office_id,act_id,revision_id,role_id,mandate_version_id),
 FOREIGN KEY(office_id,act_id,mandate_version_id,agent_id,target_id) REFERENCES mandate_versions(office_id,act_id,mandate_version_id,agent_id,target_id),
 FOREIGN KEY(office_id,dossier_id,proof_id) REFERENCES evidence,
 FOREIGN KEY(office_id,dossier_id,register_id) REFERENCES evidence,
 FOREIGN KEY(office_id,reviewer_id) REFERENCES members,
 CHECK((verdict='verify' AND proof_id IS NOT NULL) OR (verdict='reject' AND length(trim(reason))>0))
);
CREATE INDEX mandate_history ON mandate_checks(office_id,act_id,sequence_no DESC);
DO $$ DECLARE t text;BEGIN
FOREACH t IN ARRAY ARRAY['studio_journal','mandate_versions','mandate_checks'] LOOP
 EXECUTE format('ALTER TABLE ax.%I ENABLE ROW LEVEL SECURITY',t);
 EXECUTE format('ALTER TABLE ax.%I FORCE ROW LEVEL SECURITY',t);
 EXECUTE format('CREATE POLICY office_filter ON ax.%I USING(office_id=nullif(current_setting(''ax.office'',true),'''')) WITH CHECK (office_id=nullif(current_setting(''ax.office'',true),''''))',t);
 EXECUTE format('CREATE TRIGGER append_only BEFORE UPDATE OR DELETE ON ax.%I FOR EACH ROW EXECUTE FUNCTION ax.immutable_data()',t);
END LOOP; END $$;
GRANT SELECT,INSERT ON studio_journal,mandate_versions,mandate_checks TO ax_limited;
GRANT INSERT ON template_versions,clause_versions TO ax_limited;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA ax TO ax_limited;
COMMIT;
