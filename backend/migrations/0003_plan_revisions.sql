CREATE SCHEMA buildgen_design;

CREATE TABLE buildgen_design.projects (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id uuid NOT NULL REFERENCES buildgen_auth.accounts(id),
    name text NOT NULL CHECK (length(name) BETWEEN 1 AND 120),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX projects_by_owner ON buildgen_design.projects (owner_id, created_at);

CREATE TABLE buildgen_design.brief_versions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id uuid NOT NULL REFERENCES buildgen_design.projects(id),
    brief jsonb NOT NULL CHECK (jsonb_typeof(brief) = 'object'),
    confirmed_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (project_id, id)
);

CREATE TABLE buildgen_design.plans (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id uuid NOT NULL REFERENCES buildgen_design.projects(id),
    name text NOT NULL CHECK (length(name) BETWEEN 1 AND 120),
    head_revision_id uuid,
    UNIQUE (project_id, id)
);

CREATE TABLE buildgen_design.plan_revisions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id uuid NOT NULL,
    plan_id uuid NOT NULL,
    revision_number integer NOT NULL CHECK (revision_number > 0),
    parent_revision_id uuid,
    brief_version_id uuid NOT NULL,
    author_id uuid NOT NULL REFERENCES buildgen_auth.accounts(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    geometry jsonb NOT NULL CHECK (jsonb_typeof(geometry) = 'object'),
    CHECK ((revision_number = 1) = (parent_revision_id IS NULL)),
    UNIQUE (plan_id, revision_number),
    UNIQUE (plan_id, id),
    FOREIGN KEY (project_id, plan_id) REFERENCES buildgen_design.plans (project_id, id),
    FOREIGN KEY (project_id, brief_version_id) REFERENCES buildgen_design.brief_versions (project_id, id),
    FOREIGN KEY (plan_id, parent_revision_id) REFERENCES buildgen_design.plan_revisions (plan_id, id)
);

ALTER TABLE buildgen_design.plans ADD FOREIGN KEY (id, head_revision_id)
    REFERENCES buildgen_design.plan_revisions (plan_id, id);

GRANT USAGE ON SCHEMA buildgen_design TO buildgen_app;
GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA buildgen_design TO buildgen_app;
GRANT UPDATE (head_revision_id) ON buildgen_design.plans TO buildgen_app;
