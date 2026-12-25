from collections.abc import Sequence
from datetime import datetime

from ..enums import Reason
from ..types import Item, PricePoint, TradeRules

# Medals are the easiest thing to trade away.
_MEDAL_DEMAND = 10.0
_VALUABLE_RARITIES = ("legendary", "mythic")


def fold(name: str) -> str:
    """The form item names are compared in: case and outer spaces do not count."""
    return name.strip().casefold()


def is_skin(item: Item) -> bool:
    """Whether an item is a skin rather than a vehicle or a weapon."""
    return item.type.startswith("skin")


def _section(name: str) -> str:
    # The website writes both "skins" and "skin" for the same section.
    return fold(name).removesuffix("s")


def unwanted_kind(item: Item, rules: TradeRules) -> Reason | None:
    """Why the rarity or the section of an item rules it out, if either does."""
    if {fold(item.name), fold(item.id)} & {fold(name) for name in rules.wishlist}:
        return None
    rarities = {fold(rarity) for rarity in rules.accept_rarities}
    if rarities and fold(item.rarity) not in rarities:
        return Reason.UNWANTED_RARITY
    sections = {_section(name) for name in rules.accept_types}
    if sections and _section(item.type) not in sections:
        return Reason.UNWANTED_TYPE
    return None


def is_cheap_skin(item: Item, rules: TradeRules) -> bool:
    """A skin too cheap to matter; Legendary and Mythic ones are exempt."""
    return (
        is_skin(item)
        and item.value is not None
        and item.value < rules.cheap_skin_below
        and item.rarity.casefold() not in _VALUABLE_RARITIES
    )


def is_junk(item: Item, rules: TradeRules) -> bool:
    """Whether receiving an item is not worth it, whatever comes with it."""
    if fold(item.name) in {fold(name) for name in rules.wishlist}:
        return False
    if is_skin(item) and item.rarity.casefold() in _VALUABLE_RARITIES:
        return False
    return is_cheap_skin(item, rules) or (
        item.value is not None
        and item.value < rules.junk_value_below
        and item.demand < rules.junk_demand_below
    )


def _padding(item: Item, rules: TradeRules) -> bool:
    # A skin you did not ask for, so it must not carry the trade.
    return is_skin(item) and fold(item.name) not in {fold(n) for n in rules.wishlist}


def too_many_skins(skins: int, total: int, rules: TradeRules) -> bool:
    """Half of a small trade may be skins, far less of a larger one."""
    share = 50 if total <= rules.small_trade_items else rules.max_skin_percent
    return skins * 100 > total * share


def skin_problem(
    receiving: Sequence[tuple[Item, int]], rules: TradeRules
) -> Reason | None:
    """What is wrong with the share of skins on the other side, if anything."""
    if not rules.limit_skins:
        return None
    total = sum(quantity for _, quantity in receiving)
    skins = sum(quantity for item, quantity in receiving if _padding(item, rules))
    if not skins:
        return None
    if skins == total:
        return Reason.SKINS_ONLY
    if too_many_skins(skins, total, rules):
        return Reason.TOO_MANY_SKINS
    small = total <= rules.small_trade_items
    wished = {fold(name) for name in rules.wishlist}
    if small and any(
        item.demand < rules.min_vehicle_demand
        for item, _ in receiving
        if not is_skin(item) and fold(item.name) not in wished
    ):
        return Reason.WEAK_VEHICLE
    return None


def skin_padding(
    receiving: Sequence[tuple[Item, int]],
    received_medals: float,
    given: float,
    rules: TradeRules,
) -> bool:
    """Whether the trade only adds up because of skins you did not ask for."""
    if not rules.limit_skins or not any(_padding(i, rules) for i, _ in receiving):
        return False
    solid = received_medals + sum(
        (item.value or 0) * quantity
        for item, quantity in receiving
        if not _padding(item, rules)
    )
    return solid * 100 < given * rules.vehicle_cover_percent


def side_demand(offer: Sequence[tuple[Item, int]], medals_value: float) -> float | None:
    """Average demand of one side weighted by value, ``None`` if worth nothing."""
    total = medals_value
    weighted = medals_value * _MEDAL_DEMAND
    for item, quantity in offer:
        value = (item.value or 0) * quantity
        total += value
        weighted += value * item.demand
    return weighted / total if total else None


def demand_adjustment(
    rules: TradeRules, given: float | None, received: float | None
) -> float:
    """Percentage points that demand adds to, or takes off, the needed profit."""
    if not rules.use_demand or given is None or received is None:
        return 0.0
    change = (given - received) * rules.demand_penalty_percent
    return max(change, -rules.demand_gain_discount_percent)


def split_penalty(rules: TradeRules, given_count: int, received_count: int) -> float:
    """Percentage points added for turning fewer items into more."""
    # Buying items for medals alone is not a split.
    if not given_count:
        return 0.0
    return max(0, received_count - given_count) * rules.split_penalty_percent


def typical_price(
    points: Sequence[PricePoint], since: datetime, until: datetime
) -> float | None:
    """
    Median price between ``since`` and ``until``, weighted by how long it held.

    ``points`` are price changes, oldest first. Include the ones before ``since``,
    because the last of them is the price the period starts with.
    """
    held: list[tuple[float, float]] = []
    for index, point in enumerate(points):
        end = points[index + 1].at if index + 1 < len(points) else until
        seconds = (min(end, until) - max(point.at, since)).total_seconds()
        if seconds > 0:
            held.append((point.price, seconds))
    half = sum(seconds for _, seconds in held) / 2
    running = 0.0
    for price, seconds in sorted(held):
        running += seconds
        if running >= half:
            return price
    return None
