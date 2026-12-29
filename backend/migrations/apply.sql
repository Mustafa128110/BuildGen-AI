\set ON_ERROR_STOP on
BEGIN;
SELECT pg_advisory_xact_lock(486719245);
CREATE TABLE IF NOT EXISTS public.buildgen_migrations (
    version integer PRIMARY KEY,
    applied_at timestamptz NOT NULL DEFAULT now()
);
SELECT NOT EXISTS (SELECT 1 FROM public.buildgen_migrations WHERE version = 1) AS install_auth \gset
\if :install_auth
\ir 0001_auth.sql
INSERT INTO public.buildgen_migrations (version) VALUES (1);
\endif
SELECT NOT EXISTS (SELECT 1 FROM public.buildgen_migrations WHERE version = 2) AS install_usernames \gset
\if :install_usernames
\ir 0002_account_usernames.sql
INSERT INTO public.buildgen_migrations (version) VALUES (2);
\endif
SELECT NOT EXISTS (SELECT 1 FROM public.buildgen_migrations WHERE version = 3) AS install_plans \gset
\if :install_plans
\ir 0003_plan_revisions.sql
INSERT INTO public.buildgen_migrations (version) VALUES (3);
\endif
SELECT NOT EXISTS (SELECT 1 FROM public.buildgen_migrations WHERE version = 4) AS install_briefs \gset
\if :install_briefs
\ir 0004_brief_confirmation.sql
INSERT INTO public.buildgen_migrations (version) VALUES (4);
\endif
SELECT NOT EXISTS (SELECT 1 FROM public.buildgen_migrations WHERE version = 5) AS install_candidates \gset
\if :install_candidates
\ir 0005_floor_plan_candidates.sql
INSERT INTO public.buildgen_migrations (version) VALUES (5);
\endif
SELECT NOT EXISTS (SELECT 1 FROM public.buildgen_migrations WHERE version = 6) AS install_resplan \gset
\if :install_resplan
\ir 0006_resplan_candidate_method.sql
INSERT INTO public.buildgen_migrations (version) VALUES (6);
\endif
COMMIT;
