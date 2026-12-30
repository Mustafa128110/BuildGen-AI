-- BuildGen PostgreSQL design specification. PLANNED; not applied to any database.
-- Migrations implement these structures incrementally. No PostGIS extension is required.
CREATE TABLE accounts (
 id uuid PRIMARY KEY, email varchar(254) NOT NULL UNIQUE,
 password_hash text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 CHECK (email = lower(btrim(email)))
);
CREATE TABLE profiles (
 account_id uuid PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE,
 display_name varchar(80) NOT NULL CHECK (length(btrim(display_name)) > 0),
 professional_label varchar(80), updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE sessions (
 id uuid PRIMARY KEY, account_id uuid NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
 token_hash char(64) NOT NULL UNIQUE, csrf_hash char(64) NOT NULL,
 expires_at timestamptz NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 CHECK (expires_at > created_at)
);
CREATE INDEX sessions_owner_expiry ON sessions(account_id, expires_at);
CREATE TABLE projects (
 id uuid PRIMARY KEY, owner_id uuid NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
 name varchar(120) NOT NULL CHECK (length(btrim(name)) > 0),
 description varchar(2000) NOT NULL DEFAULT '', version integer NOT NULL DEFAULT 1 CHECK(version>0),
 created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX projects_owner_page ON projects(owner_id, created_at DESC, id DESC);
CREATE TABLE requirements_versions (
 id uuid PRIMARY KEY, project_id uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
 version integer NOT NULL CHECK(version>0), payload jsonb NOT NULL CHECK(jsonb_typeof(payload)='object'),
 schema_version varchar(20) NOT NULL DEFAULT '1.0',
 created_by uuid NOT NULL REFERENCES accounts(id), created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(project_id,version), UNIQUE(id,project_id)
);
CREATE TABLE floor_plans (
 id uuid PRIMARY KEY, project_id uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
 name varchar(120) NOT NULL, current_revision_id uuid,
 created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(id,project_id)
);
CREATE INDEX floor_plans_project ON floor_plans(project_id, created_at DESC, id DESC);
CREATE TABLE plan_revisions (
 id uuid PRIMARY KEY, project_id uuid NOT NULL, plan_id uuid NOT NULL,
 sequence integer NOT NULL CHECK(sequence>0), parent_revision_id uuid,
 requirements_version_id uuid NOT NULL, schema_version varchar(20) NOT NULL,
 geometry jsonb NOT NULL CHECK(jsonb_typeof(geometry)='object'), geometry_hash char(64) NOT NULL,
 note varchar(300) NOT NULL, created_by uuid NOT NULL REFERENCES accounts(id),
 created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(id,plan_id,project_id), UNIQUE(plan_id,sequence),
 FOREIGN KEY(plan_id,project_id) REFERENCES floor_plans(id,project_id) ON DELETE CASCADE,
 FOREIGN KEY(requirements_version_id,project_id) REFERENCES requirements_versions(id,project_id),
 FOREIGN KEY(parent_revision_id,plan_id,project_id) REFERENCES plan_revisions(id,plan_id,project_id) DEFERRABLE INITIALLY DEFERRED,
 CHECK ((sequence=1 AND parent_revision_id IS NULL) OR (sequence>1 AND parent_revision_id IS NOT NULL))
);
ALTER TABLE floor_plans ADD CONSTRAINT current_revision_same_plan
 FOREIGN KEY(current_revision_id,id,project_id) REFERENCES plan_revisions(id,plan_id,project_id)
 DEFERRABLE INITIALLY DEFERRED;
CREATE TABLE candidates (
 id uuid PRIMARY KEY, project_id uuid NOT NULL, plan_id uuid NOT NULL,
 requirements_version_id uuid NOT NULL, base_revision_id uuid,
 mode varchar(20) NOT NULL CHECK(mode IN ('retrieval','prompted','adapted','repair')),
 seed integer NOT NULL CHECK(seed>=0), geometry_input jsonb, schema_valid boolean NOT NULL,
 checks jsonb NOT NULL CHECK(jsonb_typeof(checks)='array'), source_reference varchar(500) NOT NULL,
 provider_version varchar(120) NOT NULL, validator_version varchar(80) NOT NULL, failure_code varchar(80), created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(id,plan_id,project_id),
 FOREIGN KEY(plan_id,project_id) REFERENCES floor_plans(id,project_id) ON DELETE CASCADE,
 FOREIGN KEY(requirements_version_id,project_id) REFERENCES requirements_versions(id,project_id),
 FOREIGN KEY(base_revision_id,plan_id,project_id) REFERENCES plan_revisions(id,plan_id,project_id),
 CHECK ((schema_valid AND geometry_input IS NOT NULL) OR (NOT schema_valid AND geometry_input IS NULL))
);
CREATE INDEX candidates_plan_page ON candidates(plan_id, created_at DESC, id DESC);
CREATE TABLE validation_reports (
 id uuid PRIMARY KEY, project_id uuid NOT NULL, plan_id uuid NOT NULL, revision_id uuid NOT NULL,
 validator_version varchar(80) NOT NULL, overall varchar(10) NOT NULL CHECK(overall IN ('pass','fail','unknown')),
 checks jsonb NOT NULL CHECK(jsonb_typeof(checks)='array'), created_at timestamptz NOT NULL DEFAULT now(),
 FOREIGN KEY(revision_id,plan_id,project_id) REFERENCES plan_revisions(id,plan_id,project_id) ON DELETE CASCADE
);
CREATE INDEX validations_revision ON validation_reports(revision_id, created_at DESC, id DESC);
CREATE TABLE repair_runs (
 id uuid PRIMARY KEY, project_id uuid NOT NULL, plan_id uuid NOT NULL, revision_id uuid NOT NULL,
 candidate_id uuid, outcome varchar(30) NOT NULL CHECK(outcome IN ('feasible','optimal','infeasible_model','unknown','unsupported','model_invalid')),
 solver_version varchar(80) NOT NULL, grid_mm integer NOT NULL CHECK(grid_mm=10),
 parameters jsonb NOT NULL, changes jsonb NOT NULL, checks_before jsonb NOT NULL, checks_after jsonb NOT NULL,
 elapsed_ms integer NOT NULL CHECK(elapsed_ms>=0), created_at timestamptz NOT NULL DEFAULT now(),
 FOREIGN KEY(revision_id,plan_id,project_id) REFERENCES plan_revisions(id,plan_id,project_id) ON DELETE CASCADE,
 FOREIGN KEY(candidate_id,plan_id,project_id) REFERENCES candidates(id,plan_id,project_id),
 CHECK ((outcome IN ('feasible','optimal') AND candidate_id IS NOT NULL) OR (outcome NOT IN ('feasible','optimal') AND candidate_id IS NULL))
);
CREATE INDEX repair_revision ON repair_runs(revision_id);
CREATE TABLE artifacts (
 id uuid PRIMARY KEY, project_id uuid NOT NULL, plan_id uuid NOT NULL, revision_id uuid NOT NULL,
 kind varchar(30) NOT NULL CHECK(kind IN ('ifc','quantity_json')), storage_key varchar(300) NOT NULL UNIQUE,
 media_type varchar(100) NOT NULL, byte_size bigint NOT NULL CHECK(byte_size>=0), sha256 char(64) NOT NULL,
 producer_version varchar(80) NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 FOREIGN KEY(revision_id,plan_id,project_id) REFERENCES plan_revisions(id,plan_id,project_id) ON DELETE CASCADE
);
CREATE INDEX artifacts_revision ON artifacts(revision_id);
CREATE TABLE trace_assets (
 id uuid PRIMARY KEY, project_id uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
 storage_key varchar(300) NOT NULL UNIQUE, media_type varchar(100) NOT NULL CHECK(media_type IN ('image/png','image/jpeg')),
 byte_size bigint NOT NULL CHECK(byte_size BETWEEN 1 AND 5000000), sha256 char(64) NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(id,project_id)
);
CREATE INDEX trace_assets_project ON trace_assets(project_id);
CREATE TABLE rate_sets (
 id uuid PRIMARY KEY, name varchar(120) NOT NULL, version integer NOT NULL CHECK(version>0),
 currency char(3) NOT NULL CHECK(currency='PKR'), location varchar(200) NOT NULL, effective_date date NOT NULL,
 status varchar(20) NOT NULL CHECK(status IN ('draft','reviewed')),
 items jsonb NOT NULL CHECK(jsonb_typeof(items)='array'), source_manifest jsonb NOT NULL,
 review_reference text, created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(name,version),
 CHECK(status<>'reviewed' OR review_reference IS NOT NULL)
);
CREATE TABLE quantity_reports (
 id uuid PRIMARY KEY, project_id uuid NOT NULL, plan_id uuid NOT NULL, revision_id uuid NOT NULL,
 rate_set_id uuid REFERENCES rate_sets(id), method_version varchar(80) NOT NULL,
 items jsonb NOT NULL, assumptions jsonb NOT NULL, unpriced_codes jsonb NOT NULL, excluded_work jsonb NOT NULL,
 currency char(3) NOT NULL CHECK(currency='PKR'), partial_total numeric(18,2) NOT NULL CHECK(partial_total>=0),
 created_at timestamptz NOT NULL DEFAULT now(),
 FOREIGN KEY(revision_id,plan_id,project_id) REFERENCES plan_revisions(id,plan_id,project_id) ON DELETE CASCADE
);
CREATE INDEX quantities_revision ON quantity_reports(revision_id, created_at DESC, id DESC);
CREATE TABLE rule_packs (
 id uuid PRIMARY KEY, name varchar(120) NOT NULL, version varchar(40) NOT NULL,
 jurisdiction varchar(120) NOT NULL, plot_category varchar(120) NOT NULL, regulation_version varchar(120) NOT NULL,
 status varchar(20) NOT NULL CHECK(status IN ('draft','verified')),
 sources jsonb NOT NULL, rules jsonb NOT NULL, review_reference text,
 created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(name,version),
 CHECK(status<>'verified' OR review_reference IS NOT NULL)
);
CREATE TABLE compliance_reports (
 id uuid PRIMARY KEY, project_id uuid NOT NULL, plan_id uuid NOT NULL, revision_id uuid NOT NULL,
 rule_pack_id uuid NOT NULL REFERENCES rule_packs(id), engine_version varchar(80) NOT NULL,
 overall varchar(10) NOT NULL CHECK(overall IN ('pass','fail','unknown')), checks jsonb NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(),
 FOREIGN KEY(revision_id,plan_id,project_id) REFERENCES plan_revisions(id,plan_id,project_id) ON DELETE CASCADE
);
CREATE INDEX compliance_revision ON compliance_reports(revision_id);
CREATE TABLE alternative_sets (
 id uuid PRIMARY KEY, project_id uuid NOT NULL, plan_id uuid NOT NULL, requirements_version_id uuid NOT NULL,
 base_revision_id uuid, parameters jsonb NOT NULL, failures jsonb NOT NULL, ranking_method varchar(200) NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(id,plan_id,project_id),
 FOREIGN KEY(plan_id,project_id) REFERENCES floor_plans(id,project_id) ON DELETE CASCADE,
 FOREIGN KEY(requirements_version_id,project_id) REFERENCES requirements_versions(id,project_id),
 FOREIGN KEY(base_revision_id,plan_id,project_id) REFERENCES plan_revisions(id,plan_id,project_id)
);
CREATE INDEX alternatives_plan ON alternative_sets(plan_id, created_at DESC, id DESC);
CREATE TABLE alternative_members (
 alternative_id uuid NOT NULL, candidate_id uuid NOT NULL, plan_id uuid NOT NULL, project_id uuid NOT NULL,
 ordinal smallint NOT NULL CHECK(ordinal BETWEEN 1 AND 3), metrics jsonb NOT NULL,
 PRIMARY KEY(alternative_id,candidate_id), UNIQUE(alternative_id,ordinal),
 FOREIGN KEY(alternative_id,plan_id,project_id) REFERENCES alternative_sets(id,plan_id,project_id) ON DELETE CASCADE,
 FOREIGN KEY(candidate_id,plan_id,project_id) REFERENCES candidates(id,plan_id,project_id)
);
CREATE INDEX alternative_members_candidate ON alternative_members(candidate_id);
CREATE TABLE request_receipts (
 account_id uuid NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
 operation_id varchar(10) NOT NULL, resource_path varchar(500) NOT NULL,
 idempotency_key uuid NOT NULL, request_hash char(64) NOT NULL,
 response_status smallint NOT NULL CHECK(response_status BETWEEN 200 AND 299), response_body jsonb,
 created_at timestamptz NOT NULL DEFAULT now(), expires_at timestamptz NOT NULL,
 PRIMARY KEY(account_id,operation_id,resource_path,idempotency_key)
);
CREATE INDEX receipts_expiry ON request_receipts(expires_at);
-- Immutable tables permit INSERT/SELECT only to the runtime role, with no direct UPDATE/DELETE.
-- Runtime DELETE on owned projects cascades child deletion; account purge is maintenance-only.
-- profiles/projects/floor_plans/sessions are the only ordinary mutable records.
-- accounts password updates are maintenance-only until a separate recovery workflow is specified.

CREATE INDEX requirements_creator ON requirements_versions(created_by);
CREATE INDEX revisions_requirements ON plan_revisions(requirements_version_id);
CREATE INDEX revisions_parent ON plan_revisions(parent_revision_id);
CREATE INDEX candidates_requirements ON candidates(requirements_version_id);
CREATE INDEX candidates_base ON candidates(base_revision_id);
CREATE INDEX repairs_candidate ON repair_runs(candidate_id);
CREATE INDEX quantities_rate ON quantity_reports(rate_set_id);
CREATE INDEX compliance_pack ON compliance_reports(rule_pack_id);
CREATE INDEX alternatives_requirements ON alternative_sets(requirements_version_id);
CREATE INDEX alternatives_base ON alternative_sets(base_revision_id);
