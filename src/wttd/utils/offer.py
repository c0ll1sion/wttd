from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from ..types import Item
from .rules import is_skin

_BANDS = 400


@dataclass(frozen=True, slots=True)
class Stock:
    """One item of the inventory that may be offered."""

    item: Item
    spare: int
    """Units that may be given."""
    owned: int


@dataclass(frozen=True, slots=True)
class Candidate:
    """One possible offer and what matters when choosing between offers."""

    items: list[tuple[Item, int]]
    value: float
    skins: int
    skin_value: float
    last_copies: int
    """Units whose loss leaves none of that item."""


# One physical item: (value, is skin, is the last copy, demand, stock index).
_Unit = tuple[float, bool, bool, float, int]
# A partial offer: (skins, -skin value, last copies, items, demand weight,
# -value, chosen stock indexes in order).
_State = tuple[int, float, int, int, float, float, tuple[int, ...]]


def _units(
    stock: Sequence[Stock], limit: float, max_items: int, keep: int, mind_skins: bool
) -> list[_Unit]:
    units: list[_Unit] = []
    for index, entry in enumerate(stock):
        value = entry.item.value or 0
        if value > limit:
            continue
        for number in range(min(entry.spare, max_items)):
            last = number == entry.owned - 1
            skin = mind_skins and is_skin(entry.item)
            units.append((value, skin, last, entry.item.demand, index))
    # Among equal units only the few best can matter: those that keep a copy and
    # those in least demand. Dropping the rest keeps big inventories fast. After
    # refusals ``keep`` is larger, because another item of the same price is then
    # the next offer.
    groups: dict[tuple[float, bool], list[int]] = {}
    for number, unit in enumerate(units):
        groups.setdefault((unit[0], unit[1]), []).append(number)
    kept: set[int] = set()
    for group in groups.values():
        kept.update(sorted(group, key=lambda n: (units[n][2], units[n][3]))[:keep])
        kept.update(sorted(group, key=lambda n: (units[n][3], units[n][2]))[:keep])
    return [units[number] for number in sorted(kept)]


def _rank(held: list[_State], state: _State, variety: int) -> None:
    # ``held`` is [shortest, lightest, best offers...]; no offer twice.
    if (state[3], state[4]) < (held[0][3], held[0][4]):
        held[0] = state
    if (state[4], state[3]) < (held[1][4], held[1][3]):
        held[1] = state
    for place in range(2, len(held)):
        if held[place][6] == state[6]:
            if state < held[place]:
                held[place] = state
            return
    if len(held) < variety + 2:
        held.append(state)
        return
    worst = max(range(2, len(held)), key=held.__getitem__)
    if state < held[worst]:
        held[worst] = state


def candidate_offers(
    stock: Sequence[Stock],
    limit: float,
    max_items: int,
    variety: int = 1,
    mind_skins: bool = True,
) -> list[Candidate]:
    """
    Ways to build an offer worth at most ``limit`` from ``stock``.

    A knapsack over the total value. Trying every combination is out of reach
    for a real inventory, so values are split into narrow bands. Each band keeps
    the shortest offer, the one with the least demand, and ``variety`` offers
    with the fewest skins and last copies. Without ``mind_skins`` a skin counts
    as any other item.
    """
    width = max(0.5, limit / _BANDS)
    empty: _State = (0, 0.0, 0, 0, 0.0, 0.0, ())
    bands: dict[int, list[_State]] = {}
    keep = max_items + 2 * (variety - 1)
    units = _units(stock, limit, max_items, keep, mind_skins)
    for value, skin, last, demand, index in units:
        # A copy of the states, so that one unit is never used twice.
        states = [empty]
        for held in bands.values():
            states.extend({id(state): state for state in held}.values())
        for skins, skin_value, copies, size, weight, total, chosen in states:
            grown = value - total
            if size == max_items or grown > limit:
                continue
            state = (
                skins + skin,
                skin_value - value * skin,
                copies + last,
                size + 1,
                weight + value * demand,
                -grown,
                (*chosen, index),
            )
            band = int(grown / width)
            if band in bands:
                _rank(bands[band], state, variety)
            else:
                bands[band] = [state, state, state]
    offers = []
    unique = {state[6]: state for held in bands.values() for state in held}
    for skins, skin_value, copies, _, _, total, chosen in unique.values():
        items = [(stock[i].item, number) for i, number in Counter(chosen).items()]
        offers.append(Candidate(items, -total, skins, -skin_value, copies))
    return offers
