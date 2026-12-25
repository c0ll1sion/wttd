from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Wish:
    """
    How much you want one item of the wishlist.

    :param quantity: How many you want to own.
    :param priority: Higher is pursued first; equal priorities go by value.
    :raises ValueError: If ``quantity`` is below 1 or a number is not whole.

    **Usage**

    .. code-block:: python

        from wttd import TradeRules, Wish

        rules = TradeRules(wishlist={"F-35G Lightning II": Wish(priority=5)})
    """

    quantity: int = 1
    priority: int = 0

    def __post_init__(self) -> None:
        for name in ("quantity", "priority"):
            value = getattr(self, name)
            if not isinstance(value, int) or isinstance(value, bool):
                raise ValueError(f"{name} must be a whole number")
        if self.quantity < 1:
            raise ValueError("quantity must be at least 1")
