from collections.abc import Callable
from typing import Any, Self, TypeVar

import requests

from .._version import __version__
from ..exceptions import ResponseFormatError
from ..network import Transport

_DEFAULT_USER_AGENT = f"wttd-client/{__version__}"

_T = TypeVar("_T")


class BaseClient:
    """
    Settings, connection lifetime and request handling shared by all methods.

    Use :class:`~wttd.WttdClient`, which adds the API methods.
    """

    def __init__(
        self,
        *,
        user_agent: str = _DEFAULT_USER_AGENT,
        timeout: float = 15.0,
        min_interval: float = 1.0,
        max_retries: int = 3,
        cache: bool = True,
        session: requests.Session | None = None,
    ) -> None:
        """
        Create a client. No request is sent until a method is called.

        :param user_agent: Name your program sends to the website.
        :param timeout: Seconds to wait for one response.
        :param min_interval: Minimum seconds between two requests.
        :param max_retries: Retries for network errors, ``429`` and ``5xx``
            responses. Not applied to your own ``session``.
        :param cache: Reuse responses for as long as the website's
            ``Cache-Control`` header allows.
        :param session: Your own :class:`requests.Session`, for example with a
            proxy. The client neither modifies nor closes it.
        :raises ValueError: If ``timeout`` is not positive, or ``min_interval``
            or ``max_retries`` is negative.

        **Usage**

        .. code-block:: python

            from wttd import WttdClient

            wttd = WttdClient(user_agent="MyBot/1.0", timeout=30)
            try:
                print(wttd.top_items()[0].name)
            finally:
                wttd.close()

        With a proxy:

        .. code-block:: python

            import requests

            from wttd import WttdClient

            session = requests.Session()
            session.proxies = {"https": "http://127.0.0.1:8080"}

            with WttdClient(session=session) as wttd:
                print(wttd.top_items()[0].name)
        """
        self._transport = Transport(
            user_agent=user_agent,
            timeout=timeout,
            min_interval=min_interval,
            max_retries=max_retries,
            cache=cache,
            session=session,
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        """
        Release the network connections. A session you passed in stays open.

        The ``with`` statement calls this for you, so prefer it.

        **Usage**

        .. code-block:: python

            from wttd import WttdClient

            with WttdClient() as wttd:
                print(wttd.top_items()[0].name)
            # the connections are closed here
        """
        self._transport.close()

    def _fetch(
        self, path: str, params: dict[str, str], parse: Callable[[Any], _T]
    ) -> _T:
        payload = self._transport.get_json(path, params)
        try:
            return parse(payload)
        except (AttributeError, KeyError, TypeError, ValueError) as error:
            raise ResponseFormatError(
                f"Unexpected data from {path}; the site API may have changed"
            ) from error
