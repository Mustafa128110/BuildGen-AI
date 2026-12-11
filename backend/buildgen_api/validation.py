import re
from dataclasses import dataclass
from string import digits, punctuation

LOCAL_ATOM = r"[a-z0-9!#$%&'*+/=?^_\x60{|}~-]+"
DOMAIN_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
EMAIL = re.compile(rf"{LOCAL_ATOM}(?:\.{LOCAL_ATOM})*@{DOMAIN_LABEL}(?:\.{DOMAIN_LABEL})+")
LEGACY_EMAIL = re.compile(r"[a-z0-9.!#$%&'*+/=?^_\x60{|}~-]+@[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+")
USERNAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{2,29}")
UNSAFE_LABEL = re.compile(r"[<>\x00-\x1f\x7f]")


class AuthValidationError(ValueError):
    def __init__(self, field: str, message: str):
        super().__init__(message)
        self.field = field


@dataclass(frozen=True)
class Credentials:
    identifier: str
    password: str
    remember: bool


@dataclass(frozen=True)
class Registration:
    username: str
    email: str
    password: str
    full_name: str
    organization: str


def valid_email(email: str) -> bool:
    local, _, domain = email.rpartition("@")
    return (
        len(email) <= 254
        and len(local) <= 64
        and EMAIL.fullmatch(email) is not None
        and any(letter.isalpha() for letter in domain.rsplit(".", 1)[-1])
    )


def text_length(text: str) -> int:
    return len(text.encode("utf-16-le", errors="surrogatepass")) // 2


def validate_password(value: object) -> str:
    if not isinstance(value, str) or not 1 <= text_length(value) <= 128 or "\0" in value:
        raise AuthValidationError("password", "Enter a password between 1 and 128 characters.")
    return value


def validate_credentials(data: dict) -> Credentials:
    value = data.get("identifier", data.get("email"))
    if not isinstance(value, str) or not value.strip():
        raise AuthValidationError("identifier", "Enter your username or email address.")
    identifier = value.strip()
    if "@" in identifier:
        if not identifier.isascii() or len(identifier) > 254 or LEGACY_EMAIL.fullmatch(identifier.lower()) is None:
            raise AuthValidationError("identifier", "Enter an email address like name@example.com.")
    elif USERNAME.fullmatch(identifier) is None:
        raise AuthValidationError("identifier", "Enter a valid username or email address.")
    password = validate_password(data.get("password"))
    remember = data.get("remember", False)
    if not isinstance(remember, bool):
        raise AuthValidationError("remember", "Choose whether to keep this device signed in.")
    return Credentials(identifier.lower(), password, remember)


def validate_registration(data: dict) -> Registration:
    username = data.get("username")
    if not isinstance(username, str) or USERNAME.fullmatch(username.strip()) is None:
        raise AuthValidationError(
            "username", "Use 3–30 characters for your username. Start with a letter and use only letters, numbers, or underscores."
        )

    email = data.get("email")
    if not isinstance(email, str) or not email.isascii() or not valid_email(email.strip().lower()):
        raise AuthValidationError("email", "Enter an email address like name@example.com.")

    raw_name = data.get("fullName")
    if not isinstance(raw_name, str) or UNSAFE_LABEL.search(raw_name):
        raise AuthValidationError("fullName", "Enter a display name of 2–80 characters without markup or control characters.")
    name = " ".join(raw_name.split())
    if not 2 <= text_length(name) <= 80 or not any(character.isalpha() for character in name):
        raise AuthValidationError("fullName", "Enter a display name of 2–80 characters with at least one letter.")

    raw_organization = data.get("organization", "")
    if not isinstance(raw_organization, str) or UNSAFE_LABEL.search(raw_organization):
        raise AuthValidationError("organization", "Enter an organization name without markup or control characters.")
    organization = " ".join(raw_organization.split())
    if text_length(organization) > 120:
        raise AuthValidationError("organization", "Use at most 120 characters for your organization.")

    password = validate_password(data.get("password"))
    missing = []
    if len(password) < 15:
        missing.append("at least 15 characters")
    if sum(character.isalpha() for character in password) < 8:
        missing.append("at least 8 letters")
    if not any(character in digits for character in password):
        missing.append("at least 1 number")
    if not any(character in punctuation for character in password):
        missing.append("at least 1 special symbol")
    if missing:
        raise AuthValidationError("password", "Password needs " + ", ".join(missing) + ".")
    if data.get("confirmPassword") != password:
        raise AuthValidationError("confirmPassword", "The two passwords do not match.")

    return Registration(username.strip().lower(), email.strip().lower(), password, name, organization)
