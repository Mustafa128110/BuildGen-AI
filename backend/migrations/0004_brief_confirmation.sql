ALTER TABLE buildgen_design.brief_versions
    ADD COLUMN confirmation_id uuid,
    ADD CONSTRAINT brief_confirmation_per_project UNIQUE (project_id, confirmation_id);
