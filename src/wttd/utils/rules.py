from collections.abc import Sequence
from datetime import datetime

from ..enums import Reason
from ..types import Item, PricePoint, TradeRules

HUGE_WIN_PERCENT = 100.0

_SECTIONS = ("vehicle", "weapon", "skin")
_VALUABLE_RARITIES = ("legendary", "mythic")
_GOOD_SKIN = 150.0


def fold(name: str) -> str:
    """The form item names are compared in: case and outer spaces do not count."""
    return name.strip().casefold()


def is_skin(item: Item) -> bool:
    """Whether an item is a skin rather than a vehicle or a weapon."""
    return item.type.startswith("skin")


def is_vehicle(item: Item) -> bool:
    """Whether an item is a vehicle."""
    return _section(item.type) == "vehicle"


def is_weapon(item: Item) -> bool:
    """Whether an item is a weapon."""
    return _section(item.type) == "weapon"


def is_item_id(name: str) -> bool:
    """Whether a name has the form of an id, such as ``skins-305``."""
    section, dash, _ = fold(name).partition("-")
    return bool(dash) and section.removesuffix("s") in _SECTIONS


def _section(name: str) -> str:
    return fold(name).removesuffix("s")


def _wished(item: Item, rules: TradeRules) -> bool:
    names = {fold(name) for name in rules.wishlist}
    return fold(item.name) in names or fold(item.id) in names


def unwanted_kind(item: Item, rules: TradeRules) -> Reason | None:
    """Why the rarity or the section of an item rules it out, if either does."""
    if _wished(item, rules):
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
        and fold(item.rarity) not in _VALUABLE_RARITIES
    )


def is_junk(item: Item, rules: TradeRules) -> bool:
    """Whether an item is worth nothing to receive."""
    if _wished(item, rules) or fold(item.rarity) in _VALUABLE_RARITIES:
        return False
    return is_cheap_skin(item, rules) or (
        item.value is not None
        and item.value < rules.junk_value_below
        and item.demand < rules.junk_demand_below
    )


def is_random_skin(item: Item, rules: TradeRules) -> bool:
    """A cheap skin you did not ask for, which must not carry a trade."""
    return (
        rules.limit_skins
        and is_skin(item)
        and (item.value or 0) < _GOOD_SKIN
        and fold(item.rarity) not in _VALUABLE_RARITIES
        and not _wished(item, rules)
    )


def too_many_skins(skins: int, total: int, rules: TradeRules) -> bool:
    """Half of a small trade may be skins, far less of a larger one."""
    share = 50 if total <= rules.small_trade_items else rules.max_skin_percent
    return skins * 100 > total * share


def skin_problem(
    receiving: Sequence[tuple[Item, int]], rules: TradeRules
) -> Reason | None:
    """What is wrong with the share of skins on the other side, if anything."""
    total = sum(quantity for _, quantity in receiving)
    skins = sum(n for item, n in receiving if is_random_skin(item, rules))
    if not skins:
        return None
    if skins == total:
        return Reason.SKINS_ONLY
    if too_many_skins(skins, total, rules):
        return Reason.TOO_MANY_SKINS
    if total <= rules.small_trade_items and any(
        0 < item.demand < rules.min_vehicle_demand
        for item, _ in receiving
        if not is_skin(item) and not _wished(item, rules)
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
    if not any(is_random_skin(item, rules) for item, _ in receiving):
        return False
    solid = received_medals + sum(
        (item.value or 0) * quantity
        for item, quantity in receiving
        if not is_random_skin(item, rules)
    )
    return solid * 100 < given * rules.vehicle_cover_percent


def side_demand(offer: Sequence[tuple[Item, int]]) -> float | None:
    """
    Average demand of the items of one side weighted by value.

    Unrated items and medals do not count; ``None`` if nothing else is there.
    """
    total = weighted = 0.0
    for item, quantity in offer:
        if not item.demand:
            continue
        value = (item.value or 0) * quantity
        total += value
        weighted += value * item.demand
    return weighted / total if total else None


def demand_adjustment(
    given: float | None, received: float | None, rules: TradeRules
) -> float:
    """Percentage points that demand adds to, or takes off, the needed profit."""
    if not rules.use_demand or given is None or received is None:
        return 0.0
    change = (given - received) * rules.demand_penalty_percent
    return max(change, -rules.demand_gain_discount_percent)


def split_penalty(given_count: int, received_count: int, rules: TradeRules) -> float:
    """Percentage points added for turning fewer items into more."""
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
