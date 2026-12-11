ALTER TABLE buildgen_auth.accounts
    ADD COLUMN username text,
    ADD CONSTRAINT accounts_username_format CHECK (username ~ '^[a-z][a-z0-9_]{2,29}$'),
    ADD CONSTRAINT accounts_username_key UNIQUE (username);
