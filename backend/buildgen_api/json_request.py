import json

from fastapi import Request
from starlette.requests import ClientDisconnect


class JsonRequestError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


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


async def json_body(request: Request, origin: str, max_bytes: int):
    if request.headers.get("origin") != origin or request.headers.get("sec-fetch-site") == "cross-site":
        raise JsonRequestError(403, "Request origin is not allowed.")
    if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
        raise JsonRequestError(415, "Send a JSON request.")
    data = bytearray()
    try:
        async for chunk in request.stream():
            if len(data) + len(chunk) > max_bytes:
                raise JsonRequestError(413, "Request is too large.")
            data.extend(chunk)
        value = json.loads(data.decode("utf-8"), parse_constant=invalid_constant)
        require_utf8_strings(value)
        return value
    except (ValueError, ClientDisconnect, RecursionError) as error:
        raise JsonRequestError(400, "Invalid JSON request.") from error
