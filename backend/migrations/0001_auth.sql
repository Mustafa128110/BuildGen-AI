CREATE SCHEMA buildgen_auth;

CREATE TABLE buildgen_auth.accounts (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email text NOT NULL UNIQUE CHECK (email = lower(email)),
    password_hash text NOT NULL,
    full_name text NOT NULL,
    organization text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE buildgen_auth.sessions (
    token_digest bytea PRIMARY KEY CHECK (octet_length(token_digest) = 32),
    account_id uuid NOT NULL REFERENCES buildgen_auth.accounts(id) ON DELETE CASCADE,
    expires_at timestamptz NOT NULL
);

CREATE INDEX sessions_expiration ON buildgen_auth.sessions (expires_at);

CREATE TABLE buildgen_auth.attempts (
    key bytea PRIMARY KEY CHECK (octet_length(key) = 32),
    attempts integer NOT NULL CHECK (attempts > 0),
    expires_at timestamptz NOT NULL
);

CREATE INDEX attempts_expiration ON buildgen_auth.attempts (expires_at);

GRANT USAGE ON SCHEMA buildgen_auth TO buildgen_app;
GRANT SELECT, INSERT ON buildgen_auth.accounts TO buildgen_app;
GRANT UPDATE (password_hash) ON buildgen_auth.accounts TO buildgen_app;
GRANT SELECT, INSERT, DELETE ON buildgen_auth.sessions TO buildgen_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON buildgen_auth.attempts TO buildgen_app;
