from datetime import timedelta
from hashlib import sha256
import re
from secrets import token_urlsafe

from anyio import CapacityLimiter
from anyio.to_thread import run_sync
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from . import auth_store
from .validation import Credentials, Registration

SESSION_COOKIE = "buildgen_session"
SESSION_LIFETIME = timedelta(hours=12)
REMEMBERED_LIFETIME = timedelta(days=30)
ATTEMPT_WINDOW = timedelta(minutes=15)
TOKEN_FORMAT = re.compile(r"[A-Za-z0-9_-]{43}")
HASHER = PasswordHasher(memory_cost=19456, time_cost=2, parallelism=1)
DUMMY_HASH = HASHER.hash(token_urlsafe(32))


class AttemptLimitReached(Exception):
    pass


def user_view(account: dict) -> dict:
    name = account["full_name"]
    return {
        "id": str(account["id"]),
        "name": name,
        "email": account["email"],
        "username": account["username"],
        "organization": account["organization"],
        "role": "Member",
        "avatar": name[:2].upper(),
        "quotaUsed": 0,
        "quotaTotal": 25,
    }


def token_digest(token: str | None) -> bytes | None:
    if token and TOKEN_FORMAT.fullmatch(token):
        return sha256(token.encode("ascii")).digest()
    return None


class AuthService:
    def __init__(self):
        self.password_workers = CapacityLimiter(4)

    async def register(self, registration: Registration) -> None:
        await self.reserve("register", registration.email, 5)
        hashed = await run_sync(HASHER.hash, registration.password, limiter=self.password_workers)
        await auth_store.insert_account(registration, hashed)

    async def login(self, credentials: Credentials, prior_token: str | None) -> tuple[dict, str] | None:
        account = await auth_store.find_account(credentials.identifier)
        key = await self.reserve("login", account["email"] if account else credentials.identifier, 10)
        hashed = account["password_hash"] if account else DUMMY_HASH
        try:
            await run_sync(HASHER.verify, hashed, credentials.password, limiter=self.password_workers)
        except (InvalidHashError, VerificationError):
            return None
        if account is None:
            return None

        replacement = None
        if HASHER.check_needs_rehash(hashed):
            replacement = await run_sync(HASHER.hash, credentials.password, limiter=self.password_workers)
        token = token_urlsafe(32)
        lifetime = REMEMBERED_LIFETIME if credentials.remember else SESSION_LIFETIME
        await auth_store.insert_session(
            account["id"], token_digest(token), lifetime, token_digest(prior_token), key, hashed, replacement,
        )
        return user_view(account), token

    async def reserve(self, action: str, identifier: str, limit: int) -> bytes:
        key = sha256(f"{action}:{identifier}".encode()).digest()
        if not await auth_store.reserve_attempt(key, limit, ATTEMPT_WINDOW):
            raise AttemptLimitReached
        return key

    async def session(self, token: str | None) -> dict | None:
        digest = token_digest(token)
        account = await auth_store.find_session(digest) if digest else None
        return user_view(account) if account else None

    async def logout(self, token: str | None) -> None:
        if digest := token_digest(token):
            await auth_store.delete_session(digest)
