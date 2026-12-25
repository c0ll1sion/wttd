from typing import Any

import requests

from ..exceptions import (
    AccessDeniedError,
    ApiError,
    RateLimitError,
    ResponseFormatError,
)


def decode_response(path: str, response: requests.Response) -> Any:
    """Return the decoded JSON body, or raise the matching client exception."""
    try:
        payload = response.json()
    except requests.JSONDecodeError:
        payload = None
    if not response.ok:
        raise _api_error(response, payload)
    if payload is None:
        raise ResponseFormatError(f"{path} returned a non-JSON response")
    return payload


def _api_error(response: requests.Response, payload: Any) -> ApiError:
    detail = payload.get("error") if isinstance(payload, dict) else None
    status = response.status_code
    message = str(detail or response.reason)
    if status == 403:
        return AccessDeniedError(status, message)
    if status == 429:
        retry_after = response.headers.get("Retry-After", "")
        seconds = float(retry_after) if retry_after.isdecimal() else None
        return RateLimitError(status, message, seconds)
    return ApiError(status, message)
