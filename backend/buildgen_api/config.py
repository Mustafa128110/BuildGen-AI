import os
from dataclasses import dataclass
from urllib.parse import urlsplit

from dotenv import load_dotenv


def origin(raw: str) -> str:
    url = urlsplit(raw)
    if (
        url.scheme not in {"http", "https"}
        or not url.hostname
        or url.username is not None
        or url.password is not None
        or url.path not in ("", "/")
        or "?" in raw or "#" in raw
        or any(character.isspace() for character in raw)
    ):
        raise ValueError("Expected an HTTP(S) origin")
    host = url.hostname
    if ":" in host:
        host = f"[{host}]"
    default_port = 443 if url.scheme == "https" else 80
    port = f":{url.port}" if url.port is not None and url.port != default_port else ""
    return f"{url.scheme}://{host}{port}"


def load_environment() -> None:
    load_dotenv(".env.local", interpolate=False)
    load_dotenv(".env", interpolate=False)


@dataclass(frozen=True)
class Settings:
    app_origin: str
    secure_cookies: bool
    database_configured: bool = False

    @classmethod
    def from_environment(cls) -> "Settings":
        app_origin = origin(os.getenv("APP_ORIGIN", "http://localhost:3000"))
        environment = os.getenv("APP_ENV") or os.getenv("NODE_ENV", "production")
        return cls(
            app_origin,
            environment == "production" or app_origin.startswith("https://"),
            bool(os.getenv("PGHOST")),
        )
