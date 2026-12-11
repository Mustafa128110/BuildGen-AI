from datetime import timedelta

from psycopg.errors import UniqueViolation

from .database import connect
from .validation import Registration


class DuplicateAccount(Exception):
    def __init__(self, field: str):
        self.field = field


async def reserve_attempt(key: bytes, limit: int, window: timedelta) -> bool:
    async with await connect() as db:
        await db.execute("DELETE FROM buildgen_auth.attempts WHERE expires_at <= now()")
        row = await (await db.execute(
            """
            INSERT INTO buildgen_auth.attempts (key, attempts, expires_at)
            VALUES (%s, 1, now() + %s)
            ON CONFLICT (key) DO UPDATE
            SET attempts = buildgen_auth.attempts.attempts + 1
            WHERE buildgen_auth.attempts.attempts < %s
            RETURNING attempts
            """,
            (key, window, limit),
        )).fetchone()
        return row is not None


async def insert_account(registration: Registration, password_hash: str) -> None:
    try:
        async with await connect() as db:
            await db.execute(
                """
                INSERT INTO buildgen_auth.accounts (username, email, password_hash, full_name, organization)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (registration.username, registration.email, password_hash, registration.full_name, registration.organization),
            )
    except UniqueViolation as error:
        field = {"accounts_email_key": "email", "accounts_username_key": "username"}.get(error.diag.constraint_name)
        if field is None:
            raise
        raise DuplicateAccount(field) from error


async def find_account(identifier: str) -> dict | None:
    async with await connect() as db:
        return await (await db.execute(
            """
            SELECT id, username, email, full_name, organization, password_hash
            FROM buildgen_auth.accounts WHERE email = %s OR username = %s
            """,
            (identifier, identifier),
        )).fetchone()


async def insert_session(
    account_id, digest: bytes, lifetime: timedelta, prior_digest: bytes | None,
    attempt_key: bytes, old_hash: str, new_hash: str | None,
) -> None:
    async with await connect() as db:
        await db.execute("DELETE FROM buildgen_auth.sessions WHERE expires_at <= now()")
        if prior_digest:
            await db.execute("DELETE FROM buildgen_auth.sessions WHERE token_digest = %s", (prior_digest,))
        if new_hash:
            await db.execute(
                "UPDATE buildgen_auth.accounts SET password_hash = %s WHERE id = %s AND password_hash = %s",
                (new_hash, account_id, old_hash),
            )
        await db.execute(
            "INSERT INTO buildgen_auth.sessions (token_digest, account_id, expires_at) VALUES (%s, %s, now() + %s)",
            (digest, account_id, lifetime),
        )
        await db.execute("DELETE FROM buildgen_auth.attempts WHERE key = %s", (attempt_key,))


async def find_session(digest: bytes) -> dict | None:
    async with await connect() as db:
        return await (await db.execute(
            """
            SELECT account.id, account.username, account.email, account.full_name, account.organization
            FROM buildgen_auth.sessions AS session
            JOIN buildgen_auth.accounts AS account ON account.id = session.account_id
            WHERE session.token_digest = %s AND session.expires_at > now()
            """,
            (digest,),
        )).fetchone()


async def delete_session(digest: bytes) -> None:
    async with await connect() as db:
        await db.execute("DELETE FROM buildgen_auth.sessions WHERE token_digest = %s", (digest,))
