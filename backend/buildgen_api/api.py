import json
import logging

from fastapi import Depends, FastAPI, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from psycopg import Error as DatabaseError
from starlette.exceptions import HTTPException
from starlette.requests import ClientDisconnect

from .auth import REMEMBERED_LIFETIME, SESSION_COOKIE, AttemptLimitReached, AuthService, token_digest
from .auth_store import DuplicateAccount
from .config import Settings
from .validation import AuthValidationError, valid_email, validate_credentials, validate_registration

ACCESS_COOKIE = "buildgen_access"
REFRESH_COOKIE = "buildgen_refresh"
REMEMBER_COOKIE = "buildgen_remember"
AUTH_HEADERS = {"Cache-Control": "private, no-store", "Vary": "Cookie"}
UNAVAILABLE = "Authentication is unavailable. Please try again."
logger = logging.getLogger(__name__)


class AuthRequestError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def auth_json(body: dict, status: int = 200) -> JSONResponse:
    return JSONResponse(body, status_code=status, headers=AUTH_HEADERS)


def clear_session(response: Response, secure: bool) -> None:
    for name in (SESSION_COOKIE, ACCESS_COOKIE, REFRESH_COOKIE, REMEMBER_COOKIE):
        response.delete_cookie(name, secure=secure, httponly=True, samesite="lax")


def invalid_constant(value: str):
    raise ValueError(f"Invalid JSON constant: {value}")


def require_utf8_strings(value) -> None:
    if isinstance(value, str):
        value.encode("utf-8")
    elif isinstance(value, dict):
        for key, child in value.items():
            key.encode("utf-8")
            require_utf8_strings(child)
    elif isinstance(value, list):
        for child in value:
            require_utf8_strings(child)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_environment()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)
    accounts = AuthService() if settings.database_configured else None

    def unavailable() -> JSONResponse:
        return auth_json({"success": False, "user": None, "error": UNAVAILABLE}, 503)

    @app.exception_handler(DatabaseError)
    async def database_error(_request: Request, error: DatabaseError):
        logger.warning("Authentication database operation failed (SQLSTATE %s)", error.sqlstate)
        return unavailable()

    @app.exception_handler(AttemptLimitReached)
    async def auth_limit(_request: Request, _error: AttemptLimitReached):
        return auth_json({"success": False, "error": "Too many attempts. Please try again later."}, 429)

    @app.exception_handler(AuthValidationError)
    async def validation_error(_request: Request, error: AuthValidationError):
        return auth_json({"success": False, "error": str(error), "field": error.field}, 400)

    @app.exception_handler(DuplicateAccount)
    async def duplicate_account(_request: Request, error: DuplicateAccount):
        message = (
            "That username is already taken. Choose another username."
            if error.field == "username"
            else "That email is already registered. Sign in or use a different email address."
        )
        return auth_json({"success": False, "error": message, "field": error.field}, 409)

    async def auth_body(request: Request) -> dict:
        if request.headers.get("origin") != settings.app_origin or request.headers.get("sec-fetch-site") == "cross-site":
            raise AuthRequestError(403, "Request origin is not allowed.")
        if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
            raise AuthRequestError(415, "Send a JSON request.")
        data = bytearray()
        try:
            async for chunk in request.stream():
                if len(data) + len(chunk) > 8192:
                    raise AuthRequestError(413, "Request is too large.")
                data.extend(chunk)
            value = json.loads(data.decode("utf-8"), parse_constant=invalid_constant)
            require_utf8_strings(value)
        except (ValueError, ClientDisconnect, RecursionError) as error:
            raise AuthRequestError(400, "Invalid JSON request.") from error
        return value if isinstance(value, dict) else {}

    @app.exception_handler(AuthRequestError)
    async def auth_error(_request: Request, error: AuthRequestError):
        return auth_json({"success": False, "error": str(error)}, error.status)

    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, error: HTTPException):
        response = auth_json({"success": False, "error": f"{error.detail}."}, error.status_code)
        response.headers.update(error.headers or {})
        return response

    @app.post("/api/auth/login")
    async def login(request: Request, data: dict = Depends(auth_body)):
        credentials = validate_credentials(data)
        if accounts is None:
            return unavailable()
        result = await accounts.login(credentials, request.cookies.get(SESSION_COOKIE))
        if result is None:
            return auth_json({"success": False, "error": "The username, email, or password is incorrect."}, 401)
        user, token = result
        response = auth_json({"success": True, "user": user})
        response.set_cookie(
            SESSION_COOKIE,
            token,
            httponly=True,
            secure=settings.secure_cookies,
            samesite="lax",
            max_age=int(REMEMBERED_LIFETIME.total_seconds()) if credentials.remember else None,
        )
        return response

    @app.post("/api/auth/register")
    async def register(data: dict = Depends(auth_body)):
        registration = validate_registration(data)
        if accounts is None:
            return unavailable()
        await accounts.register(registration)
        return auth_json({"success": True, "message": "Account created. You can now sign in."}, 201)

    @app.post("/api/auth/send-otp")
    async def send_otp(data: dict = Depends(auth_body)):
        email = data.get("email")
        if not isinstance(email, str) or not valid_email(email.strip().lower()):
            raise AuthRequestError(400, "Valid email is required.")
        return auth_json({"success": False, "error": "Email verification is not available."}, 503)

    @app.post("/api/auth/verify-otp")
    async def verify_otp(data: dict = Depends(auth_body)):
        email, code = data.get("email"), data.get("token")
        if not isinstance(email, str) or not email.strip() or not isinstance(code, str) or not code.strip():
            raise AuthRequestError(400, "Email and verification token are required.")
        return auth_json({"success": False, "error": "Email verification is not available."}, 503)

    @app.api_route("/api/auth/session", methods=["GET", "HEAD"])
    async def session(request: Request):
        if accounts is None:
            response = unavailable()
        else:
            user = await accounts.session(request.cookies.get(SESSION_COOKIE))
            if user is not None:
                return auth_json({"success": True, "user": user})
            response = auth_json({"success": False, "user": None}, 401)
        clear_session(response, settings.secure_cookies)
        return response

    @app.post("/api/auth/logout", dependencies=[Depends(auth_body)])
    async def logout(request: Request):
        token = request.cookies.get(SESSION_COOKIE)
        if accounts is not None:
            await accounts.logout(token)
        elif token_digest(token):
            return unavailable()
        response = auth_json({"success": True})
        clear_session(response, settings.secure_cookies)
        return response

    @app.get("/auth/confirm")
    async def confirm():
        return RedirectResponse("/sign-in?error=confirmation", status_code=303, headers={
            "Cache-Control": "private, no-store",
            "Referrer-Policy": "no-referrer",
        })

    return app
