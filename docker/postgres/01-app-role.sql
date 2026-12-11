\set ON_ERROR_STOP on
\getenv app_password BUILDGEN_DB_PASSWORD

SELECT format('CREATE ROLE buildgen_app LOGIN PASSWORD %L', :'app_password')
WHERE NOT EXISTS (
    SELECT 1 FROM pg_roles WHERE rolname = 'buildgen_app'
)
\gexec

GRANT CONNECT ON DATABASE buildgen TO buildgen_app;