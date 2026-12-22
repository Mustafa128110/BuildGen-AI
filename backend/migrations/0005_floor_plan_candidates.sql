CREATE TABLE buildgen_design.floor_plan_candidates (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id uuid NOT NULL,
    plan_id uuid NOT NULL,
    brief_version_id uuid NOT NULL,
    base_revision_id uuid,
    request_id uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    method text NOT NULL CHECK (method IN ('fixture', 'prompted', 'retrieved')),
    geometry jsonb NOT NULL CHECK (jsonb_typeof(geometry) = 'object'),
    room_mapping jsonb NOT NULL CHECK (jsonb_typeof(room_mapping) = 'object'),
    checks jsonb NOT NULL CHECK (jsonb_typeof(checks) = 'object'),
    provenance jsonb NOT NULL CHECK (jsonb_typeof(provenance) = 'object'),
    UNIQUE (plan_id, request_id),
    UNIQUE (project_id, plan_id, brief_version_id, id),
    FOREIGN KEY (project_id, plan_id) REFERENCES buildgen_design.plans (project_id, id),
    FOREIGN KEY (project_id, brief_version_id) REFERENCES buildgen_design.brief_versions (project_id, id),
    FOREIGN KEY (plan_id, base_revision_id) REFERENCES buildgen_design.plan_revisions (plan_id, id)
);

ALTER TABLE buildgen_design.plan_revisions
    ADD COLUMN candidate_id uuid,
    ADD FOREIGN KEY (project_id, plan_id, brief_version_id, candidate_id)
        REFERENCES buildgen_design.floor_plan_candidates (project_id, plan_id, brief_version_id, id);

GRANT SELECT, INSERT ON buildgen_design.floor_plan_candidates TO buildgen_app;
