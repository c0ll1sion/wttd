from ..types import Item
from .base import WttdError


class ItemNotFoundError(WttdError):
    """
    No item has exactly the requested name.

    **Usage**

    .. code-block:: python

        from wttd import ItemNotFoundError, WttdClient

        with WttdClient() as wttd:
            try:
                wttd.find("Gold")
            except ItemNotFoundError as error:
                print("Did you mean:", ", ".join(error.suggestions))
    """

    def __init__(self, name: str, suggestions: list[str]) -> None:
        hint = f"; similar: {', '.join(suggestions)}" if suggestions else ""
        super().__init__(f"No item named {name!r}{hint}")
        self.name = name
        """The name that was asked for."""
        self.suggestions = suggestions
        """Similar names returned by the website."""


class AmbiguousItemError(ItemNotFoundError):
    """
    Several items share the name, so its price would be a guess.

    Its ``suggestions`` are their ids; use one of them instead of the name.

    **Usage**

    .. code-block:: python

        from wttd import AmbiguousItemError, WttdClient

        with WttdClient() as wttd:
            try:
                wttd.find("BTR-80")
            except AmbiguousItemError as error:
                print("Pick an id:", error.suggestions)
    """


class UnpricedItemError(WttdError):
    """
    The operation needs a price and the item has none.

    **Usage**

    .. code-block:: python

        from wttd import Item, UnpricedItemError, appraise


        def value_of(item: Item) -> int | None:
            try:
                return appraise([(item, 1)])
            except UnpricedItemError:
                return None
    """

    def __init__(self, item: Item) -> None:
        super().__init__(f"{item.name!r} has no medal value ({item.raw_value})")
        self.item = item
        """The item without a price."""
