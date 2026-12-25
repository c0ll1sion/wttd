from .base import WttdError


class TransportError(WttdError):
    """
    No response was received: a network failure or a timeout.

    **Usage**

    .. code-block:: python

        from wttd import TransportError, WttdClient

        with WttdClient(timeout=10) as wttd:
            try:
                wttd.top_items()
            except TransportError:
                print("The website is unreachable, try again later")
    """


class ResponseFormatError(WttdError):
    """
    The response could not be understood.

    This usually means the website has changed its API and the client needs an
    update.
    """


class ApiError(WttdError):
    """
    The website answered with an HTTP error status.

    **Usage**

    .. code-block:: python

        from wttd import ApiError, WttdClient

        with WttdClient() as wttd:
            try:
                wttd.search("@No such item >")
            except ApiError as error:
                print(error.status, error.message)
    """

    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"HTTP {status}: {message}")
        self.status = status
        """HTTP status code."""
        self.message = message
        """Error text sent by the website."""


class AccessDeniedError(ApiError):
    """
    HTTP 403: the website refused the client.

    Retrying does not help, so stop instead of repeating the request.

    **Usage**

    .. code-block:: python

        from wttd import AccessDeniedError, WttdClient

        with WttdClient() as wttd:
            try:
                wttd.recent_updates()
            except AccessDeniedError as error:
                raise SystemExit(f"Stopping: {error}") from error
    """


class RateLimitError(ApiError):
    """
    HTTP 429 that persisted through all retries.

    **Usage**

    .. code-block:: python

        import time

        from wttd import RateLimitError, WttdClient

        with WttdClient() as wttd:
            try:
                wttd.top_items()
            except RateLimitError as error:
                time.sleep(error.retry_after or 60)
    """

    def __init__(self, status: int, message: str, retry_after: float | None) -> None:
        super().__init__(status, message)
        self.retry_after = retry_after
        """Seconds the website asks to wait, if it said so."""
