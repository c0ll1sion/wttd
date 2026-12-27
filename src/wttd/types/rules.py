import math
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from typing import cast

from .wish import Wish

_FLAGS = (
    "accept_gifts",
    "reject_junk",
    "limit_skins",
    "use_demand",
    "accept_unrated",
    "allow_loss",
    "allow_review",
)
_NOT_NEGATIVE = (
    "start_profit_percent",
    "gift_below_percent",
    "junk_value_below",
    "junk_demand_below",
    "cheap_skin_below",
    "max_skin_percent",
    "vehicle_cover_percent",
    "min_vehicle_demand",
    "demand_penalty_percent",
    "demand_gain_discount_percent",
    "split_penalty_percent",
    "max_loss_percent",
    "min_offer_percent",
    "raise_percent",
)
_PERCENTAGES = ("medal_percent", "min_offer_percent", "gift_below_percent")
_LIMITS = ("max_loss_value", "max_profit_percent", "max_price_swing_percent")
_NAME_LISTS = ("keep", "avoid", "accept_rarities", "accept_types", "sell")
_SECTIONS = ("vehicle", "weapon", "skin")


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
    What you trade: what you want, what you never give or take, and how you pay.

    Only ``wishlist`` needs setting. The defaults never trade at a loss, ask
    for more when you lose demand or get many small items, ignore cheap extras and
    pay with as few items as possible. To pass these together
    with the settings of the bot, use :meth:`~wttd.BotSettings.create`.

    :param wishlist: Items you want, as ``{name: quantity}`` or ``{name: Wish}``.
        Up to that quantity they are never offered; spare copies are.
    :param keep: Names of items never to give away.
    :param reserve: How many of an item you keep, as ``{name: count}``.
    :param avoid: Names of items never to receive.
    :param accept_rarities: The only rarities to receive, such as ``["Mythic"]``;
        empty accepts all. Wishlist items are always accepted.
    :param accept_types: The only sections to receive from: ``vehicles``,
        ``weapons``, ``skins``; empty accepts all. Wishlist items are always
        accepted.
    :param min_profit_percent: Profit every trade needs. A negative number lets
        a trade lose that much.
    :param start_profit_percent: The first offer built for you asks for at most
        this profit.
    :param max_offer_items: The most items on your side, counting every copy.
    :param give_first: Sections to pay with first, such as
        ``["weapons", "vehicles", "skins"]``; empty has no preference.
    :param medal_percent: Share of the price to pay in medals, 0 to 100. With
        100 a cheap skin goes along.
    :param sell: Names of items you sell when the other side offers only medals.
    :param accept_gifts: Take offers worth far more than you can pay, sending a
        cheap skin along.
    :param gift_below_percent: An offer is a gift when all you may give is worth
        less than this share of it.
    :param reject_junk: Refuse any trade that contains junk. Otherwise junk only
        counts as nothing.
    :param junk_value_below: Junk is worth less than this many medals.
    :param junk_demand_below: Junk has a demand below this.
    :param cheap_skin_below: A skin below this value is junk whatever its
        demand. Legendary and Mythic items never are.
    :param limit_skins: Do not let random cheap skins carry a trade.
    :param small_trade_items: Up to this many received items a trade is small and
        half of them may be random skins.
    :param max_skin_percent: The most random skins in a larger trade, in percent
        of its items.
    :param vehicle_cover_percent: In a trade that needs random skins to pay, the
        rest must cover this percent of what you give.
    :param min_vehicle_demand: The least demand of the vehicles in a small trade
        that needs random skins to pay.
    :param use_demand: Ask for more profit when you lose demand.
    :param demand_penalty_percent: Extra profit per point of demand lost.
    :param demand_gain_discount_percent: The most the needed profit may drop when
        demand rises. It can turn an even trade into a small loss.
    :param split_penalty_percent: Extra profit per item received beyond the
        number you give.
    :param accept_unrated: Take items with a demand of 0, which means that the
        website has not rated them.
    :param allow_loss: Allow a loss to get a wishlist item.
    :param max_loss_percent: The most to lose on it, in percent of what you give.
    :param max_loss_value: The most to lose on it in medals, or ``None``. The
        stricter limit wins.
    :param min_offer_percent: No offer below this share of the most you would pay
        is made.
    :param raise_percent: How much more the next offer to the same player gives
        after a refusal.
    :param max_profit_percent: Doubt trades with more profit than this.
    :param max_price_swing_percent: Doubt received items whose price differs from
        the usual one of the last 30 days by more than this.
    :param allow_review: Ask you about a doubtful trade instead of declining it.
    :raises ValueError: If a setting has the wrong type or range.

    **Usage**

    .. code-block:: python

        from wttd import TradeRules, WttdClient

        rules = TradeRules(min_profit_percent=10, keep=["Gold Rush"])
        with WttdClient() as wttd:
            print(wttd.decide_trade({"BTR-80": 1}, {"Money": 3}, rules=rules).action)
    """

    wishlist: Mapping[str, Wish | int] = field(default_factory=dict, hash=False)
    keep: Collection[str] = frozenset()
    reserve: Mapping[str, int] = field(default_factory=dict, hash=False)
    avoid: Collection[str] = frozenset()
    accept_rarities: Collection[str] = frozenset()
    accept_types: Collection[str] = frozenset()
    min_profit_percent: float = 0.0
    start_profit_percent: float = 15.0
    max_offer_items: int = 12
    give_first: Collection[str] = ()
    medal_percent: float = 0.0
    sell: Collection[str] = frozenset()
    accept_gifts: bool = True
    gift_below_percent: float = 50.0
    reject_junk: bool = False
    junk_value_below: float = 50.0
    junk_demand_below: float = 2.0
    cheap_skin_below: float = 50.0
    limit_skins: bool = True
    small_trade_items: int = 4
    max_skin_percent: float = 25.0
    vehicle_cover_percent: float = 90.0
    min_vehicle_demand: float = 3.0
    use_demand: bool = True
    demand_penalty_percent: float = 5.0
    demand_gain_discount_percent: float = 0.0
    split_penalty_percent: float = 2.0
    accept_unrated: bool = True
    allow_loss: bool = False
    max_loss_percent: float = 5.0
    max_loss_value: float | None = 500.0
    min_offer_percent: float = 70.0
    raise_percent: float = 3.0
    max_profit_percent: float | None = None
    max_price_swing_percent: float | None = None
    allow_review: bool = False

    @property
    def wishes(self) -> dict[str, Wish]:
        """The wishlist with every quantity as a :class:`~wttd.Wish`."""
        return cast(dict[str, Wish], self.wishlist)

    def __post_init__(self) -> None:
        self._check_numbers()
        order = self.give_first
        if not isinstance(order, list | tuple) or not all(
            isinstance(name, str)
            and name.strip().casefold().removesuffix("s") in _SECTIONS
            for name in order
        ):
            raise ValueError("give_first must list vehicles, weapons or skins")
        object.__setattr__(self, "give_first", tuple(order))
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

    def _check_numbers(self) -> None:
        for name in _FLAGS:
            if not isinstance(getattr(self, name), bool):
                raise ValueError(f"{name} must be true or false")
        least = self.min_profit_percent
        if not _is_number(least) or least <= -100:
            raise ValueError("min_profit_percent must be a number above -100")
        for name in _NOT_NEGATIVE:
            value = getattr(self, name)
            if not _is_number(value) or value < 0:
                raise ValueError(f"{name} must be a number, 0 or more")
        for name in _PERCENTAGES:
            value = getattr(self, name)
            if not _is_number(value) or not 0 <= value <= 100:
                raise ValueError(f"{name} must be a number from 0 to 100")
        if self.max_loss_percent >= 100:
            raise ValueError("max_loss_percent must be below 100")
        for name in _LIMITS:
            value = getattr(self, name)
            if value is not None and (not _is_number(value) or value < 0):
                raise ValueError(f"{name} must be a number, 0 or more, or omitted")
        if type(self.small_trade_items) is not int or self.small_trade_items < 0:
            raise ValueError("small_trade_items must be a whole number, 0 or more")
        if type(self.max_offer_items) is not int or self.max_offer_items < 1:
            raise ValueError("max_offer_items must be a whole number, 1 or more")
