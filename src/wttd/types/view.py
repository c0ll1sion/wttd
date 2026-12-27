from dataclasses import dataclass

from .trade import TradeResult


@dataclass(frozen=True, slots=True, kw_only=True)
class ViewItem:
    """
    One line of a trade window, with what the item is worth.

    **Usage**

    .. code-block:: python

        from wttd import ViewItem

        line = ViewItem(name="LAV-AD", quantity=2, value=374, demand=5.1, total=748)
        print(line.name, line.total)
    """

    name: str
    """Name of the item."""
    quantity: int
    """How many copies are in."""
    value: float | None
    """Price of one copy, or ``None`` while it is not known."""
    demand: float | None
    """Demand rating from 0 to 10, or ``None`` while it is not known."""
    total: float | None
    """Price of all copies."""


@dataclass(frozen=True, slots=True, kw_only=True)
class TradeView:
    """
    Both sides of the open trade window with prices, ready to be drawn.

    **Usage**

    .. code-block:: python

        from wttd import PriceBook, TradeBot, TradeWindow, WttdClient

        with WttdClient() as wttd:
            bot = TradeBot(PriceBook(wttd))
            bot.open("SomePlayer", {"Money": 3})
            view = bot.update(TradeWindow(receive={"BTR-80": 1})).view
            for line in view.receive:
                print(line.name, line.quantity, line.value, line.demand)
    """

    give: tuple[ViewItem, ...] = ()
    """Your side."""
    receive: tuple[ViewItem, ...] = ()
    """The other side."""
    give_medals: int = 0
    """Medals on your side."""
    receive_medals: int = 0
    """Medals on the other side."""
    trade: TradeResult | None = None
    """Totals and profit at full prices, ``None`` while a price is not known."""
