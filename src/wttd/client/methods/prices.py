import time
from collections.abc import Callable, Iterator
from datetime import datetime

from ...enums import TimeRange
from ...exceptions import WttdError
from ...parsers import parse_history, parse_updates
from ...types import ItemRef, PricePoint, PriceUpdate
from .items import ItemMethods

_HISTORY_PATH = "/api/items/price-history"
_MAX_UPDATES = 20


def _check_limit(limit: int) -> None:
    if not 1 <= limit <= _MAX_UPDATES:
        raise ValueError(f"limit must be between 1 and {_MAX_UPDATES}")


class PriceMethods(ItemMethods):
    """Methods for price history and price changes."""

    def price_history(
        self, item: ItemRef, time_range: TimeRange = TimeRange.MONTH
    ) -> list[PricePoint]:
        """
        Get the price history of one item.

        :param item: The item, or its exact name. Passing an
            :class:`~wttd.Item` saves the request that looks the name up.
        :param time_range: Period to cover.
        :return: Price points, the oldest first. May be empty for a short period.
        :raises ItemNotFoundError: If the name matches no item.
        :raises ValueError: If ``time_range`` is not a known period.

        **Usage**

        .. code-block:: python

            from wttd import TimeRange, WttdClient

            with WttdClient() as wttd:
                points = wttd.price_history("Gold Rush", TimeRange.YEAR)
                if points:
                    prices = [point.price for point in points]
                    print(f"low {min(prices):g}, high {max(prices):g}")
        """
        period = TimeRange(time_range).value
        params = {"timeRange": period, "itemId": self._resolve(item).id}
        return self._fetch(_HISTORY_PATH, params, parse_history)

    def recent_updates(self, limit: int = 8) -> list[PriceUpdate]:
        """
        Get the items whose price changed most recently.

        :param limit: How many items to return, from 1 to 20.
        :return: Updates, the newest first, each with the item's recent history.
        :raises ValueError: If ``limit`` is out of range.

        **Usage**

        .. code-block:: python

            from wttd import WttdClient

            with WttdClient() as wttd:
                for update in wttd.recent_updates(limit=5):
                    before, after = update.previous.price, update.current.price
                    print(f"{update.name}: {before:g} -> {after:g}")
        """
        _check_limit(limit)
        params = {"limit": str(limit)}
        return self._fetch(_HISTORY_PATH, params, parse_updates)

    def watch_updates(
        self,
        *,
        interval: float = 120.0,
        limit: int = _MAX_UPDATES,
        include_existing: bool = False,
        on_error: Callable[[WttdError], None] | None = None,
    ) -> Iterator[PriceUpdate]:
        """
        Poll the website forever and yield price updates as they appear.

        The first poll only records the current state, so nothing is yielded
        until a price changes. The iterator blocks between polls; leave the loop
        with ``break``.

        :param interval: Seconds between polls. Each response is about 1 MB
            before compression, so keep it at 60 or more.
        :param limit: Recent items compared on each poll, from 1 to 20. If more
            change between two polls, the oldest changes are missed.
        :param include_existing: Also yield the items listed at the first poll.
        :param on_error: Called with every :class:`~wttd.WttdError`, after which
            polling goes on. Without it the error is raised and iteration ends.
        :return: Endless iterator of updates, the oldest first within one poll.
        :raises ValueError: If ``interval`` or ``limit`` is invalid. Raised by
            this call itself, not on the first iteration.

        **Usage**

        .. code-block:: python

            from wttd import AccessDeniedError, WttdClient, WttdError


            def report(error: WttdError) -> None:
                if isinstance(error, AccessDeniedError):
                    raise error  # a refusal will not pass by itself
                print(f"Poll failed: {error}")


            with WttdClient() as wttd:
                for update in wttd.watch_updates(interval=60, on_error=report):
                    print(f"{update.name}: {update.current.price:g}")
        """
        if interval <= 0:
            raise ValueError("interval must be positive")
        _check_limit(limit)
        return self._watch(interval, limit, include_existing, on_error)

    def _watch(
        self,
        interval: float,
        limit: int,
        include_existing: bool,
        on_error: Callable[[WttdError], None] | None,
    ) -> Iterator[PriceUpdate]:
        seen: dict[str, datetime] = {}
        report = include_existing
        while True:
            try:
                updates = self.recent_updates(limit)
            except WttdError as error:
                if on_error is None:
                    raise
                on_error(error)
            else:
                fresh = [u for u in updates if seen.get(u.item_id) != u.current.at]
                seen.update((u.item_id, u.current.at) for u in fresh)
                if report:
                    yield from sorted(fresh, key=lambda u: u.current.at)
                report = True
            time.sleep(interval)
