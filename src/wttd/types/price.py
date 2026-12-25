from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class PricePoint:
    """
    Price of an item at a moment in time.

    **Usage**

    .. code-block:: python

        from wttd import WttdClient

        with WttdClient() as wttd:
            for point in wttd.price_history("Gold Rush"):
                print(f"{point.at:%d.%m.%Y %H:%M} UTC: {point.price:g}")
    """

    at: datetime
    """When the price was set (timezone-aware, UTC)."""
    price: float
    """Price in medals."""


@dataclass(frozen=True, slots=True)
class PriceUpdate:
    """
    A recently repriced item together with its recent price history.

    **Usage**

    .. code-block:: python

        from wttd import WttdClient

        with WttdClient() as wttd:
            for update in wttd.recent_updates():
                change = update.change_percent
                if change is not None and change > 0:
                    print(f"{update.name} rose by {change:.1f}%")
    """

    item_id: str
    """Identifier of the item, equal to :attr:`Item.id`."""
    name: str
    """Display name of the item."""
    history: tuple[PricePoint, ...]
    """Recent price points, oldest first. Never empty."""

    @property
    def current(self) -> PricePoint:
        """The latest price point."""
        return self.history[-1]

    @property
    def previous(self) -> PricePoint:
        """The point before :attr:`current`, or the same one if there is no other."""
        return self.history[-2:][0]

    @property
    def change_percent(self) -> float | None:
        """Change from :attr:`previous` in percent, ``None`` if that price was 0."""
        before = self.previous.price
        return (self.current.price - before) / before * 100 if before else None
