import json
import logging
import os
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING

from ..enums import TimeRange
from ..exceptions import (
    AmbiguousItemError,
    ApiError,
    ItemNotFoundError,
    WttdError,
)
from ..types import Item, PricePoint
from ..utils import fold

if TYPE_CHECKING:
    from ..client import WttdClient

PRICE_AGE = 3600.0
READY_PRICE_AGE = 60.0
_UNKNOWN_TTL = 3600.0
_HISTORY_TTL = 3600.0
_FEW_NAMES = 8

_log = logging.getLogger("wttd.prices")


class PriceBook:
    """
    Cached item prices, each with the time it was fetched.

    A price younger than ``max_age`` is used without asking the website. An
    older one is fetched again; if that fails it is still returned, and
    :meth:`is_stale` tells so. One instance can be shared between threads.

    :param client: Client used to fetch prices.
    :param path: JSON file to keep the prices in between runs.
    :param clock: Source of the current time in seconds since the epoch.

    **Usage**

    .. code-block:: python

        from wttd import PriceBook, WttdClient

        with WttdClient() as wttd:
            prices = PriceBook(wttd)
            item = prices.find("BTR-80", max_age=3600)
            print(item.value, prices.is_stale(item, max_age=3600))
    """

    def __init__(
        self,
        client: "WttdClient",
        path: str | os.PathLike[str] | None = None,
        *,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._client = client
        self._path = Path(path) if path else None
        self._clock = clock
        self._lock = threading.Lock()
        self._items: dict[str, tuple[Item, float]] = {}
        self._unknown: dict[str, tuple[float, list[str]]] = {}
        self._named: dict[str, set[str]] = {}
        self._histories: dict[str, tuple[float, list[PricePoint]]] = {}
        self._browse_lock = threading.Lock()
        self._browsed_at = float("-inf")
        self._cursor: Item | None = None
        self._seen: set[str] = set()
        self._load()

    def find(self, reference: str | Item, max_age: float) -> Item:
        """
        Get an item by its exact name or id, without similar matches.

        :param reference: Name or id; an :class:`~wttd.Item` is returned as is.
        :param max_age: Seconds after which the price is fetched again.
        :return: The item, possibly stale if the website cannot be asked.
        :raises ItemNotFoundError: If the website has no such item.
        :raises AmbiguousItemError: If several items have this name.
        :raises WttdError: If it cannot be asked and nothing is cached.

        **Usage**

        .. code-block:: python

            from wttd import PriceBook, WttdClient

            with WttdClient() as wttd:
                print(PriceBook(wttd).find("BTR-80", max_age=600).raw_value)
        """
        if isinstance(reference, Item):
            return reference
        key = fold(reference)
        with self._lock:
            self._check(key, reference)
            entry = self._items.get(key)
            if entry and self._clock() - entry[1] <= max_age:
                return entry[0]
            missing = self._unknown.get(key)
            if missing and self._clock() - missing[0] <= _UNKNOWN_TTL:
                raise ItemNotFoundError(reference, missing[1])
        try:
            results = self._client.search(entry[0].name if entry else reference)
        except WttdError:
            if entry:
                return entry[0]
            raise
        with self._lock:
            self._store(results)
            self._check(key, reference)
            for item in results:
                if key in (fold(item.name), fold(item.id)):
                    return item
            similar = [item.name for item in results]
            self._unknown[key] = (self._clock(), similar)
            self._items.pop(key, None)
        raise ItemNotFoundError(reference, similar)

    def is_stale(self, item: Item, max_age: float) -> bool:
        """
        Whether the cached price of an item is older than ``max_age`` seconds.

        :param item: An item returned by :meth:`find`.
        :param max_age: Oldest acceptable age in seconds.
        :return: ``False`` for an item this book has never held.

        **Usage**

        .. code-block:: python

            from wttd import PriceBook, WttdClient

            with WttdClient() as wttd:
                prices = PriceBook(wttd)
                item = prices.find("BTR-80", max_age=600)
                print(prices.is_stale(item, max_age=600))
        """
        with self._lock:
            entry = self._items.get(fold(item.name))
            return entry is not None and self._clock() - entry[1] > max_age

    def load(self, names: Iterable[str], max_age: float) -> list[str]:
        """
        Fetch prices ahead of time, so that trades do not wait for them.

        Call it at start and every so often, for your inventory and wishlist.

        :param names: Item names; those cached and young enough are skipped.
        :param max_age: Seconds after which a price is fetched again.
        :return: The names the website does not know.
        :raises WttdError: If the website cannot be asked and nothing is cached.

        **Usage**

        .. code-block:: python

            from wttd import PriceBook, WttdClient

            with WttdClient() as wttd:
                unknown = PriceBook(wttd).load(["BTR-80", "Money"], max_age=600)
                print(unknown)
        """
        names = list(names)
        if len(self.missing(names, max_age)) > _FEW_NAMES:
            self.load_all(max_age)
        unknown = []
        for name in names:
            try:
                self.find(name, max_age)
            except ItemNotFoundError:
                unknown.append(name)
        return unknown

    def load_all(self, max_age: float, seconds: float | None = None) -> bool:
        """
        Fetch the price list of the website, twenty items per request.

        The whole list takes about twenty seconds. With ``seconds`` it is fetched
        in parts: call it again until it returns ``True``. The very cheapest
        items may be left out; :meth:`find` fetches them one by one.

        :param max_age: Seconds after which the list is fetched again.
        :param seconds: Return after about this long, finished or not.
        :return: Whether the list is complete.
        :raises WttdError: If the website cannot be asked.

        **Usage**

        .. code-block:: python

            from wttd import PriceBook, WttdClient

            with WttdClient() as wttd:
                prices = PriceBook(wttd)
                while not prices.load_all(max_age=3600, seconds=2):
                    print("still loading")
        """
        with self._browse_lock:
            started = self._clock()
            if started - self._browsed_at <= max_age:
                return True
            while self._browse():
                if seconds is not None and self._clock() - started >= seconds:
                    return False
            self._browsed_at = self._clock()
            return True

    def cached(self, name: str) -> Item | None:
        """
        Get an item without asking the website.

        :param name: Name or id.
        :return: The item with its last known price, or ``None`` if it was never
            fetched or the name is not unique.

        **Usage**

        .. code-block:: python

            from wttd import PriceBook, WttdClient

            with WttdClient() as wttd:
                prices = PriceBook(wttd)
                prices.load(["BTR-80"], max_age=600)
                print(prices.cached("BTR-80"))
        """
        key = fold(name)
        with self._lock:
            entry = self._items.get(key)
            unique = len(self._named.get(key, ())) < 2
            return entry[0] if entry and unique else None

    def missing(self, names: Iterable[str], max_age: float) -> list[str]:
        """
        List the names that :meth:`find` would ask the website about.

        :param names: Item names or ids.
        :param max_age: Oldest acceptable age in seconds.
        :return: Those of them without a fresh price.

        **Usage**

        .. code-block:: python

            from wttd import PriceBook, WttdClient

            with WttdClient() as wttd:
                print(PriceBook(wttd).missing(["BTR-80"], max_age=600))
        """
        with self._lock:
            now = self._clock()
            return [name for name in names if not self._known(fold(name), now, max_age)]

    def _known(self, key: str, now: float, max_age: float) -> bool:
        if len(self._named.get(key, ())) > 1:
            return True
        entry = self._items.get(key)
        if entry and now - entry[1] <= max_age:
            return True
        unknown = self._unknown.get(key)
        return unknown is not None and now - unknown[0] <= _UNKNOWN_TTL

    def _browse(self) -> bool:
        cursor = self._cursor
        try:
            found = (
                self._client.worth_at_most(cursor)
                if cursor
                else self._client.top_items()
            )
        except ApiError as error:
            if error.status != 404:
                raise
            found = []
        with self._lock:
            self._store(found, READY_PRICE_AGE)
        new = [i for i in found if i.value is not None and i.id not in self._seen]
        if not new:
            self._cursor, self._seen = None, set()
            return False
        self._seen.update(item.id for item in new)
        self._cursor = min(new, key=lambda item: item.value or 0)
        return True

    def history(self, item: Item) -> list[PricePoint]:
        """
        Get the whole price history of an item, kept for an hour.

        :param item: The item.
        :return: Price points, the oldest first.
        :raises WttdError: If the website cannot be asked.

        **Usage**

        .. code-block:: python

            from wttd import PriceBook, WttdClient

            with WttdClient() as wttd:
                prices = PriceBook(wttd)
                item = prices.find("BTR-80", max_age=600)
                print(len(prices.history(item)))
        """
        with self._lock:
            kept = self._histories.get(item.id)
            if kept and self._clock() - kept[0] <= _HISTORY_TTL:
                return list(kept[1])
        points = self._client.price_history(item, TimeRange.ALL)
        with self._lock:
            self._histories[item.id] = (self._clock(), points)
        return list(points)

    def _check(self, key: str, reference: str) -> None:
        ids = self._named.get(key, set())
        if len(ids) > 1:
            raise AmbiguousItemError(reference, sorted(ids))

    def _store(self, items: list[Item], age: float = 0.0) -> None:
        now = self._clock() - age
        for item in items:
            self._named.setdefault(fold(item.name), set()).add(item.id)
            self._items[fold(item.name)] = self._items[fold(item.id)] = (item, now)
            self._unknown.pop(fold(item.name), None)
        if self._path and items:
            self._save(self._path)

    def _save(self, path: Path) -> None:
        unique = {item.id: (item, at) for item, at in self._items.values()}
        rows = [{**asdict(item), "fetched_at": at} for item, at in unique.values()]
        draft = path.with_name(path.name + ".tmp")
        try:
            draft.write_text(json.dumps(rows), encoding="utf-8")
            os.replace(draft, path)
        except OSError as error:
            _log.warning("Could not save prices to %s: %s", path, error)

    def _load(self) -> None:
        if not self._path or not self._path.exists():
            return
        try:
            for row in json.loads(self._path.read_text(encoding="utf-8")):
                at = float(row.pop("fetched_at"))
                item = Item(**row)
                self._items[fold(item.name)] = self._items[fold(item.id)] = (item, at)
                self._named.setdefault(fold(item.name), set()).add(item.id)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            _log.warning("Ignoring the price file %s: %s", self._path, error)
            self._items.clear()
