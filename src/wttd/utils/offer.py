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
    rank: int = 0
    """Place of its section in the paying order, 0 first."""


@dataclass(frozen=True, slots=True)
class Candidate:
    """One possible offer and what matters when choosing between offers."""

    items: list[tuple[Item, int]]
    value: float
    skins: int
    skin_value: float
    last_copies: int
    """Units whose loss leaves none of that item."""
    penalty: float = 0.0
    """Value given out of the paying order, weighted by how far out."""


_Unit = tuple[float, bool, bool, float, int, int]
_State = tuple[
    float, int, float, int, bool, bool, int, int, float, float, tuple[int, ...]
]


def _units(
    stock: Sequence[Stock],
    limit: float,
    max_units: int,
    variety: int,
    mind_skins: bool,
) -> list[_Unit]:
    units: list[_Unit] = []
    for index, entry in enumerate(stock):
        value = entry.item.value or 0
        if not 0 < value <= limit:
            continue
        for number in range(min(entry.spare, int(limit // value), max_units)):
            last = number == entry.owned - 1
            skin = mind_skins and is_skin(entry.item)
            units.append((value, skin, last, entry.item.demand, entry.rank, index))
    groups: dict[tuple[float, bool, int], list[int]] = {}
    for number, unit in enumerate(units):
        groups.setdefault((unit[0], unit[1], unit[4]), []).append(number)
    kept: set[int] = set()
    for (value, _, _), group in groups.items():
        keep = min(int(limit // value), max_units) + 2 * (variety - 1)
        kept.update(sorted(group, key=lambda n: (units[n][2], units[n][3]))[:keep])
        kept.update(sorted(group, key=lambda n: (units[n][3], units[n][2]))[:keep])
    return [units[number] for number in sorted(kept)]


def _cells(state: _State) -> tuple[int, int, float]:
    return state[6] + state[7], state[6], state[8]


def _size(state: _State) -> tuple[int, int, float]:
    return state[6], state[6] + state[7], state[8]


def _demand(state: _State) -> tuple[float, int]:
    return state[8], state[6]


_KEEPERS = (_cells, _size, _demand)


def _rank(held: list[_State], state: _State, variety: int) -> None:
    for place, key in enumerate(_KEEPERS):
        if key(state) < key(held[place]):
            held[place] = state
    for place in range(len(_KEEPERS), len(held)):
        if held[place][10] == state[10]:
            if state < held[place]:
                held[place] = state
            return
    if len(held) < variety + len(_KEEPERS):
        held.append(state)
        return
    worst = max(range(len(_KEEPERS), len(held)), key=held.__getitem__)
    if state < held[worst]:
        held[worst] = state


def candidate_offers(
    stock: Sequence[Stock],
    limit: float,
    slots: int,
    variety: int = 1,
    mind_skins: bool = True,
    max_units: int = 1000,
) -> list[Candidate]:
    """
    Ways to build an offer worth at most ``limit`` from ``stock``.

    ``slots`` is the number of different items an offer may hold, as copies of
    one item share a cell of the trade window, and ``max_units`` the number of
    items counting every copy.

    A knapsack over the total value. Trying every combination is out of reach
    for a real inventory, so values are split into narrow bands. Each band keeps
    the offer in the fewest cells, the one of the fewest items, the one with the
    least demand, and ``variety`` offers that follow the paying order best, then
    have the fewest skins and last copies, then some copies of the same items
    and few items. Without ``mind_skins`` a skin counts as any other item.
    """
    width = max(0.5, limit / _BANDS)
    empty: _State = (0.0, 0, 0.0, 0, False, True, 0, 0, 0.0, 0.0, ())
    bands: dict[int, list[_State]] = {}
    units = _units(stock, limit, max_units, variety, mind_skins)
    for value, skin, last, demand, rank, index in units:
        states = [empty]
        for held in bands.values():
            states.extend({id(state): state for state in held}.values())
        for state in states:
            penalty, skins, skin_value, copies, _, _, size, extra = state[:8]
            weight, total, chosen = state[8:]
            grown = value - total
            stacks = bool(chosen) and chosen[-1] == index
            cells = size + extra
            full = size == max_units or (cells == slots and not stacks)
            if full or grown > limit:
                continue
            grew = (
                penalty + value * rank,
                skins + skin,
                skin_value - value * skin,
                copies + last,
                size > 0 and cells + (not stacks) == 1,
                extra - stacks == 0,
                size + 1,
                extra - stacks,
                weight + value * demand,
                -grown,
                (*chosen, index),
            )
            band = int(grown / width)
            if band in bands:
                _rank(bands[band], grew, variety)
            else:
                bands[band] = [grew] * (len(_KEEPERS) + 1)
    offers = []
    unique = {state[10]: state for held in bands.values() for state in held}
    for state in unique.values():
        chosen = state[10]
        items = [(stock[i].item, number) for i, number in Counter(chosen).items()]
        offers.append(
            Candidate(items, -state[9], state[1], -state[2], state[3], state[0])
        )
    return offers
