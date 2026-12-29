ALTER TABLE buildgen_design.floor_plan_candidates
    DROP CONSTRAINT floor_plan_candidates_method_check,
    ADD CONSTRAINT floor_plan_candidates_method_check
        CHECK (method IN ('fixture', 'prompted', 'retrieved', 'resplan'));
