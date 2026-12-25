import math
from collections.abc import Collection, Iterable

from ..exceptions import UnpricedItemError
from ..types import Item

_MEDAL_SHARE_AFTER_TAX = 0.9


def check_offer(quantities: Collection[int], medals: int) -> None:
    """Raise :class:`ValueError` for an impossible offer."""
    if medals < 0:
        raise ValueError("medals must not be negative")
    if any(quantity < 1 for quantity in quantities):
        raise ValueError("quantities must be positive")


def appraise(offer: Iterable[tuple[Item, int]], medals: int = 0) -> int:
    """
    Value one side of a trade without sending any request.

    Use it when you already have :class:`~wttd.Item` objects, for example to
    compare many offers after fetching the items once.

    :param offer: ``(item, quantity)`` pairs.
    :param medals: Medals added to this side, taxed by 10% as on the website.
    :return: Total value in medals, rounded the way the website rounds it.
    :raises UnpricedItemError: If an item has no price (the website counts it
        as 0).
    :raises ValueError: If a quantity is below 1 or ``medals`` is negative.

    **Usage**

    .. code-block:: python

        from wttd import TradeResult, WttdClient, appraise

        with WttdClient() as wttd:
            gold_rush = wttd.find("Gold Rush")
            btr = wttd.find("BTR-80")

        result = TradeResult(
            given=appraise([(gold_rush, 2)]),
            received=appraise([(btr, 1)], medals=30),
        )
        print(result.verdict)
    """
    pairs = list(offer)
    check_offer([quantity for _, quantity in pairs], medals)
    total: float = math.floor(_MEDAL_SHARE_AFTER_TAX * medals)
    for item, quantity in pairs:
        if item.value is None:
            raise UnpricedItemError(item)
        total += item.value * quantity
    # JavaScript's Math.round, which rounds halves up.
    return math.floor(total + 0.5)
