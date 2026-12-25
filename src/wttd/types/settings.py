import math
from dataclasses import dataclass, field

from .rules import TradeRules

_TIMES = (
    "settle_time",
    "item_timeout",
    "review_timeout",
    "request_cooldown",
    "max_price_age",
)
_COUNTS = ("max_refusals", "slots", "price_retries")


@dataclass(frozen=True, slots=True, kw_only=True)
class BotSettings:
    """
    How :class:`~wttd.TradeBot` runs a trade. Times are in seconds.

    :param rules: How offers are judged and built.
    :param max_refusals: Refusals after which a player is not asked for that item
        again.
    :param slots: Item slots on one side of the trade window, counting every unit.
    :param settle_time: Quiet time before a changed window is judged.
    :param item_timeout: How long the other side may take.
    :param review_timeout: How long you may take to decide a ``review``.
    :param request_cooldown: Pause between two trade requests.
    :param max_price_age: An older price makes the trade a ``review``.
    :param price_retries: Attempts to reach the website before declining.
    :param max_session_loss: The most to lose over the whole session, in medals.
    :param test_mode: Judge and log everything, but never press ready.
    :raises ValueError: If a setting has the wrong type or range.

    **Usage**

    .. code-block:: python

        from wttd import BotSettings, TradeRules

        settings = BotSettings(
            rules=TradeRules(wishlist={"BTR-80": 1}),
            test_mode=True,
        )
    """

    rules: TradeRules = field(default_factory=TradeRules)
    max_refusals: int = 3
    slots: int = 18
    settle_time: float = 2.0
    item_timeout: float = 30.0
    review_timeout: float = 30.0
    request_cooldown: float = 10.0
    max_price_age: float = 3600.0
    price_retries: int = 2
    max_session_loss: float | None = 1000.0
    test_mode: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.test_mode, bool):
            raise ValueError("test_mode must be true or false")
        for name in _TIMES:
            value = getattr(self, name)
            if type(value) not in (int, float) or not 0 <= value < math.inf:
                raise ValueError(f"{name} must be a number of seconds")
        for name in _COUNTS:
            value = getattr(self, name)
            if type(value) is not int or value < 0:
                raise ValueError(f"{name} must be a whole number, 0 or more")
        if not 1 <= self.slots <= 50:
            raise ValueError("slots must be between 1 and 50")
        if self.max_refusals < 1:
            raise ValueError("max_refusals must be at least 1")
        loss = self.max_session_loss
        if loss is not None and (type(loss) not in (int, float) or not loss >= 0):
            raise ValueError("max_session_loss must be 0 or more, or omitted")
