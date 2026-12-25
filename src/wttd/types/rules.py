import math
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field

from .wish import Wish

_FLAGS = (
    "use_demand",
    "reject_junk",
    "limit_skins",
    "accept_unrated",
    "accept_gifts",
    "allow_review",
    "allow_loss",
    "count_unwanted_items",
)
_NOT_NEGATIVE = (
    "demand_penalty_percent",
    "demand_gain_discount_percent",
    "split_penalty_percent",
    "junk_value_below",
    "junk_demand_below",
    "cheap_skin_below",
    "small_trade_items",
    "max_skin_percent",
    "vehicle_cover_percent",
    "min_vehicle_demand",
    "max_loss_percent",
    "start_profit_percent",
    "min_offer_percent",
    "raise_percent",
)
_OPTIONAL = ("max_loss_value",)
_LIMITS = ("max_profit_percent", "max_price_swing_percent")
_NAME_LISTS = ("keep", "avoid", "accept_rarities", "accept_types")


def _is_number(value: object) -> bool:
    return (
        isinstance(value, int | float)
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _wishes(value: object) -> dict[str, Wish]:
    if not isinstance(value, Mapping):
        raise ValueError("wishlist must be an object of item names")
    wishes = {}
    for name, wish in value.items():
        if not isinstance(name, str):
            raise ValueError("wishlist must be an object of item names")
        if isinstance(wish, Wish):
            wishes[name] = wish
        elif isinstance(wish, Mapping) and wish.keys() <= {"quantity", "priority"}:
            wishes[name] = Wish(**wish)
        else:
            wishes[name] = Wish(quantity=wish)
    return wishes


@dataclass(frozen=True, slots=True, kw_only=True)
class TradeRules:
    """
    The trader's own settings for judging and building offers.

    The profit an offer needs, in percent of what you give, is
    ``min_profit_percent``, plus ``demand_penalty_percent`` for every point of
    demand you lose, plus ``split_penalty_percent`` for every item you receive
    beyond the number you give. With ``allow_loss``, an offer that brings a
    wishlist item only has to stay within the loss limits.

    :param min_profit_percent: Profit every offer needs. Negative allows a loss.
    :param use_demand: Look at demand at all.
    :param demand_penalty_percent: Extra profit per point of demand lost.
    :param demand_gain_discount_percent: The most the needed profit may drop
        when demand rises; 0 never lowers it.
    :param split_penalty_percent: Extra profit per extra item received.
    :param wishlist: Items you want, as ``{name: Wish}`` or ``{name: quantity}``.
        They are never offered.
    :param keep: Names of items never to give away.
    :param reserve: How many of an item you keep, as ``{name: count}``.
    :param avoid: Names of items never to receive.
    :param accept_rarities: The only rarities to receive, such as ``["Mythic"]``;
        empty accepts all. Wishlist items are always accepted.
    :param accept_types: The only sections to receive from: ``vehicles``,
        ``weapons``, ``skins``; empty accepts all. Wishlist items are always
        accepted.
    :param reject_junk: Decline any offer that would give you junk.
    :param junk_value_below: Junk is worth less than this many medals.
    :param junk_demand_below: Junk has a demand below this.
    :param cheap_skin_below: A skin below this value is junk, whatever its
        demand, unless it is Legendary or Mythic.
    :param limit_skins: Refuse offers that are mostly or padded with skins.
    :param small_trade_items: A trade with at most this many received items is
        small; half of them may be skins.
    :param max_skin_percent: The most skins a larger trade may hold, in percent
        of its items.
    :param vehicle_cover_percent: In a trade with skins, the rest must be worth
        at least this percent of what you give.
    :param min_vehicle_demand: In a small trade with skins, the least demand
        the vehicles may have.
    :param count_unwanted_items: Count the value of items that are not on the
        wishlist when a wishlist item is offered.
    :param allow_loss: Allow a loss to get a wishlist item.
    :param max_loss_percent: The most to lose, in percent of what you give.
    :param max_loss_value: The most to lose in medals. The stricter limit wins.
    :param start_profit_percent: The first offer built for you asks for at most
        this profit; later ones give more.
    :param min_offer_percent: No offer below this share of the most you would
        pay is made, because it would only be refused.
    :param raise_percent: How much more the next offer should give after a
        refusal, if the inventory allows it.
    :param accept_unrated: Accept received items with a demand of 0, which
        usually means the website has not rated them. They still count as 0.
    :param accept_gifts: Accept offers where you give nothing.
    :param max_profit_percent: Doubt offers that are better than this.
    :param max_price_swing_percent: Doubt received items whose price differs
        from their usual price of the last 30 days by more than this. Costs one
        request per received item.
    :param allow_review: Answer doubtful offers with ``review`` instead of
        ``decline``. Unknown items and stale prices are always ``review``.
    :raises ValueError: If a setting has the wrong type or range.

    **Usage**

    .. code-block:: python

        from wttd import TradeRules, WttdClient

        rules = TradeRules(min_profit_percent=10, keep=["Gold Rush"])
        with WttdClient() as wttd:
            print(wttd.decide_trade({"BTR-80": 1}, {"Money": 3}, rules=rules).action)
    """

    min_profit_percent: float = 0.0
    use_demand: bool = True
    demand_penalty_percent: float = 5.0
    demand_gain_discount_percent: float = 0.0
    split_penalty_percent: float = 5.0
    wishlist: Mapping[str, Wish] = field(default_factory=dict, hash=False)
    keep: Collection[str] = frozenset()
    reserve: Mapping[str, int] = field(default_factory=dict, hash=False)
    avoid: Collection[str] = frozenset()
    accept_rarities: Collection[str] = frozenset()
    accept_types: Collection[str] = frozenset()
    reject_junk: bool = True
    junk_value_below: float = 50.0
    junk_demand_below: float = 2.0
    cheap_skin_below: float = 50.0
    limit_skins: bool = True
    small_trade_items: float = 4
    max_skin_percent: float = 25.0
    vehicle_cover_percent: float = 90.0
    min_vehicle_demand: float = 3.0
    count_unwanted_items: bool = False
    allow_loss: bool = False
    max_loss_percent: float = 5.0
    max_loss_value: float | None = 500.0
    start_profit_percent: float = 15.0
    min_offer_percent: float = 70.0
    raise_percent: float = 3.0
    accept_unrated: bool = False
    accept_gifts: bool = False
    max_profit_percent: float | None = None
    max_price_swing_percent: float | None = None
    allow_review: bool = False

    def __post_init__(self) -> None:
        # Settings often arrive as JSON, where "false" must not pass for True.
        for name in _FLAGS:
            if not isinstance(getattr(self, name), bool):
                raise ValueError(f"{name} must be true or false")
        if not _is_number(self.min_profit_percent):
            raise ValueError("min_profit_percent must be a number")
        for name in _NOT_NEGATIVE:
            value = getattr(self, name)
            if not _is_number(value) or value < 0:
                raise ValueError(f"{name} must be a number, 0 or more")
        if self.max_loss_percent >= 100:
            raise ValueError("max_loss_percent must be below 100")
        for name in _OPTIONAL:
            value = getattr(self, name)
            if value is not None and (not _is_number(value) or value < 0):
                raise ValueError(f"{name} must be a number, 0 or more, or omitted")
        for name in _LIMITS:
            value = getattr(self, name)
            if value is not None and (not _is_number(value) or value <= 0):
                raise ValueError(f"{name} must be a positive number or omitted")
        for name in _NAME_LISTS:
            value = getattr(self, name)
            if (
                isinstance(value, str | Mapping)
                or not isinstance(value, Collection)
                or not all(isinstance(entry, str) for entry in value)
            ):
                raise ValueError(f"{name} must be a list of names")
            object.__setattr__(self, name, frozenset(value))
        if not isinstance(self.reserve, Mapping) or not all(
            isinstance(name, str) and type(count) is int and count >= 0
            for name, count in self.reserve.items()
        ):
            raise ValueError("reserve must be an object of item names and counts")
        object.__setattr__(self, "reserve", dict(self.reserve))
        object.__setattr__(self, "wishlist", _wishes(self.wishlist))
