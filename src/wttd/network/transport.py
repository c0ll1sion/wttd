import re
import threading
import time
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

from ..exceptions import TransportError
from .responses import decode_response

BASE_URL = "https://wttd.trade"

_RETRIED_STATUSES = (429, 500, 502, 503, 504)
_MAX_AGE = re.compile(r"max-age=(\d+)")

_CacheKey = tuple[str, tuple[tuple[str, str], ...]]


class Transport:
    """Thread-safe, paced, caching ``GET`` requests that return decoded JSON."""

    def __init__(
        self,
        *,
        user_agent: str,
        timeout: float,
        min_interval: float,
        max_retries: int,
        cache: bool,
        session: requests.Session | None,
    ) -> None:
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        if min_interval < 0 or max_retries < 0:
            raise ValueError("min_interval and max_retries must not be negative")
        self._owns_session = session is None
        if session is None:
            session = requests.Session()
            retry = Retry(
                total=max_retries,
                backoff_factor=1,
                status_forcelist=_RETRIED_STATUSES,
                raise_on_status=False,
            )
            session.mount(BASE_URL, HTTPAdapter(max_retries=retry))
        self._session = session
        # Sent per request so that a caller's session is never modified.
        # The website rejects requests that do not carry its own Origin.
        self._headers = {
            "User-Agent": user_agent,
            "Origin": BASE_URL,
            "Accept": "application/json",
        }
        self._timeout = timeout
        self._min_interval = min_interval
        self._cache_enabled = cache
        self._cache: dict[_CacheKey, tuple[float, Any]] = {}
        self._next_request_at = 0.0
        self._lock = threading.Lock()

    def close(self) -> None:
        if self._owns_session:
            self._session.close()

    def get_json(self, path: str, params: dict[str, str]) -> Any:
        key = (path, tuple(params.items()))
        with self._lock:
            cached = self._cache.get(key)
            if cached and cached[0] > time.monotonic():
                return cached[1]
            time.sleep(max(0.0, self._next_request_at - time.monotonic()))
            try:
                response = self._session.get(
                    BASE_URL + path,
                    params=params,
                    headers=self._headers,
                    timeout=self._timeout,
                )
            except requests.RequestException as error:
                raise TransportError(f"Request to {path} failed: {error}") from error
            finally:
                self._next_request_at = time.monotonic() + self._min_interval
            payload = decode_response(path, response)
            if self._cache_enabled:
                self._remember(key, response, payload)
            return payload

    def _remember(
        self, key: _CacheKey, response: requests.Response, payload: Any
    ) -> None:
        # Keep the payload for as long as the website's Cache-Control allows.
        max_age = _MAX_AGE.search(response.headers.get("Cache-Control", ""))
        if not max_age:
            return
        now = time.monotonic()
        self._cache = {k: entry for k, entry in self._cache.items() if entry[0] > now}
        self._cache[key] = (now + int(max_age[1]), payload)
