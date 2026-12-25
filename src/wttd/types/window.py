from collections.abc import Mapping
from dataclasses import dataclass, field

# The game's cells on one side of the trade window. Copies of an item share one.
TRADE_SLOTS = 12


@dataclass(frozen=True, slots=True)
class TradeWindow:
    """
    What the trade window shows right now, read by the trading script.

    :param give: Your side, as ``{item name: quantity}``.
    :param receive: The other side, in the same form.
    :param give_medals: Medals on your side.
    :param receive_medals: Medals on the other side.
    :raises ValueError: If a quantity is below 1 or medals are negative.

    **Usage**

    .. code-block:: python

        from wttd import TradeWindow

        window = TradeWindow(give={"Money": 2}, receive={"BTR-80": 1})
    """

    give: Mapping[str, int] = field(default_factory=dict)
    receive: Mapping[str, int] = field(default_factory=dict)
    give_medals: int = 0
    receive_medals: int = 0

    def __post_init__(self) -> None:
        # Copies, so that a caller who reuses its dicts cannot hide a change.
        object.__setattr__(self, "give", dict(self.give))
        object.__setattr__(self, "receive", dict(self.receive))
        counts = [*self.give.values(), *self.receive.values()]
        if any(type(count) is not int or count < 1 for count in counts):
            raise ValueError("quantities must be whole numbers, 1 or more")
        for medals in (self.give_medals, self.receive_medals):
            if type(medals) is not int or medals < 0:
                raise ValueError("medals must be a whole number, 0 or more")
