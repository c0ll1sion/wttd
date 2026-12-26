from ...enums import Currency
from ...exceptions import AmbiguousItemError, ItemNotFoundError, UnpricedItemError
from ...parsers import parse_items
from ...types import Item, ItemRef
from ..base import BaseClient


class ItemMethods(BaseClient):
    """Methods that look items up."""

    def search(self, query: str) -> list[Item]:
        """
        Search items by name or description.

        The website returns at most 10 items and puts an exact name match first.

        :param query: Text to look for.
        :return: Matching items, or an empty list.
        :raises ValueError: If ``query`` is blank.
        :raises ApiError: If the website rejects the query.

        **Usage**

        .. code-block:: python

            from wttd import WttdClient

            with WttdClient() as wttd:
                for item in wttd.search("gold"):
                    print(f"{item.name}: {item.raw_value} medals")
        """
        if not query.strip():
            raise ValueError("query must not be blank")
        return self._fetch("/api/search", {"q": query}, parse_items)

    def find(self, name: str) -> Item:
        """
        Get the one item with exactly this name, ignoring case.

        Similar names are never substituted, so a trade bot cannot pick the wrong
        item by accident.

        :param name: Full name of the item, for example ``"Gold Rush"``.
        :return: The item.
        :raises ItemNotFoundError: If no item has this name. Its ``suggestions``
            attribute lists similar ones.
        :raises AmbiguousItemError: If several items have this name.
        :raises ValueError: If ``name`` is blank.

        **Usage**

        .. code-block:: python

            from wttd import ItemNotFoundError, WttdClient

            with WttdClient() as wttd:
                try:
                    item = wttd.find("gold rush")
                except ItemNotFoundError as error:
                    print("Did you mean:", ", ".join(error.suggestions))
                else:
                    print(f"{item.name} is worth {item.raw_value} medals")
        """
        results = self.search(name)
        wanted = name.strip().casefold()
        named = [item for item in results if item.name.casefold() == wanted]
        if len(named) > 1:
            raise AmbiguousItemError(name, [item.id for item in named])
        if named:
            return named[0]
        raise ItemNotFoundError(name, [item.name for item in results])

    def top_items(self, by: Currency = Currency.MEDALS) -> list[Item]:
        """
        Get the five most expensive items.

        :param by: Currency to rank by.
        :return: Five items, the most expensive first.
        :raises ValueError: If ``by`` is not a known currency.

        **Usage**

        .. code-block:: python

            from wttd import Currency, WttdClient

            with WttdClient() as wttd:
                for place, item in enumerate(wttd.top_items(Currency.MEDALS), 1):
                    print(f"{place}. {item.name}: {item.raw_value}")
        """
        params = {"filter": Currency(by).value}
        return self._fetch("/api/top-items", params, parse_items)

    def worth_at_most(self, item: ItemRef) -> list[Item]:
        """
        Get items worth the same as ``item`` or less.

        :param item: Reference item, or its exact name.
        :return: Up to 20 items, the most valuable first, without the reference
            item. Many cheap items share one price, so for them the whole list
            may have that price.
        :raises ItemNotFoundError: If the name matches no item.
        :raises UnpricedItemError: If the reference item has no price.

        **Usage**

        .. code-block:: python

            from wttd import WttdClient

            with WttdClient() as wttd:
                for item in wttd.worth_at_most("Gold Rush"):
                    print(item.name, item.raw_value)
        """
        return self._search_by_value(item, ">")

    def worth_at_least(self, item: ItemRef) -> list[Item]:
        """
        Get items worth the same as ``item`` or more.

        :param item: Reference item, or its exact name.
        :return: Up to 20 items, the cheapest first, without the reference item.
        :raises ItemNotFoundError: If the name matches no item.
        :raises UnpricedItemError: If the reference item has no price.

        **Usage**

        Find upgrades that people actually want:

        .. code-block:: python

            from wttd import WttdClient

            with WttdClient() as wttd:
                for item in wttd.worth_at_least("Gold Rush"):
                    if item.demand >= 3:
                        print(f"{item.name}: {item.raw_value}, demand {item.demand:g}")
        """
        return self._search_by_value(item, "<")

    def _resolve(self, reference: ItemRef) -> Item:
        return reference if isinstance(reference, Item) else self.find(reference)

    def _search_by_value(self, reference: ItemRef, operator: str) -> list[Item]:
        item = self._resolve(reference)
        if item.value is None:
            raise UnpricedItemError(item)
        matches = self.search(f"@{item.name} {operator}")
        return [match for match in matches if match.id != item.id]
