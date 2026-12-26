import math
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from functools import partial

from ..enums import Action, Reason
from ..exceptions import ItemNotFoundError
from ..types import (
    TRADE_SLOTS,
    Decision,
    Item,
    ItemRef,
    Offer,
    PricePoint,
    TradeResult,
    TradeRules,
)
from ..utils import (
    HUGE_WIN_PERCENT,
    Candidate,
    Stock,
    appraise,
    candidate_offers,
    check_offer,
    demand_adjustment,
    fold,
    is_cheap_skin,
    is_junk,
    is_random_skin,
    is_skin,
    side_demand,
    skin_padding,
    skin_problem,
    split_penalty,
    too_many_skins,
    typical_price,
    unwanted_kind,
)

_USUAL_PERIOD = timedelta(days=30)
_SAME_PRICE = 0.02
_MEDALS_ARRIVE = 0.9
_KEPT_RARITIES = ("legendary", "mythic")

_Side = list[tuple[Item, int]]
_Signature = frozenset[tuple[str, int]]

_refuse = partial(Decision, action=Action.DECLINE)


@dataclass
class _Lookup:
    """One side of a trade with what is known about its prices."""

    side: _Side = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    unpriced: list[str] = field(default_factory=list)
    stale: list[str] = field(default_factory=list)


def _name(reference: ItemRef) -> str:
    return reference.name if isinstance(reference, Item) else reference


def _named(item: Item, names: Collection[str]) -> bool:
    wanted = {fold(name) for name in names}
    return fold(item.name) in wanted or fold(item.id) in wanted


def _held(item: Item, table: dict[str, int]) -> int:
    return max(table.get(fold(item.name), 0), table.get(fold(item.id), 0))


def _signature(offer: Sequence[tuple[str, int]]) -> _Signature:
    return frozenset((fold(name), count) for name, count in offer)


def _count(candidate: Candidate) -> int:
    return sum(quantity for _, quantity in candidate.items)


def _stacking(candidate: Candidate) -> tuple[bool, bool, int, int]:
    units, kinds = _count(candidate), len(candidate.items)
    return kinds == 1 and units > 1, kinds == units, units, kinds - units


def _medals_for(value: float) -> int:
    return math.ceil(max(0.0, value) / _MEDALS_ARRIVE)


def _problem(*lookups: _Lookup) -> Decision | None:
    for reason, attribute in (
        (Reason.UNKNOWN_ITEM, "unknown"),
        (Reason.UNPRICED_ITEM, "unpriced"),
        (Reason.STALE_PRICE, "stale"),
    ):
        if names := tuple(n for side in lookups for n in getattr(side, attribute)):
            return Decision(
                action=Action.REVIEW,
                reason=reason,
                items=names,
                suggestions=tuple(s for side in lookups for s in side.suggestions),
            )
    return None


def _barred(incoming: _Lookup, rules: TradeRules) -> Decision | None:
    avoided = tuple(i.name for i, _ in incoming.side if _named(i, rules.avoid))
    if avoided:
        return _refuse(reason=Reason.BLOCKED_ITEM, items=avoided)
    kinds = [(unwanted_kind(i, rules), i.name) for i, _ in incoming.side]
    for reason, _ in kinds:
        if reason:
            names = tuple(name for other, name in kinds if other is reason)
            return _refuse(reason=reason, items=names)
    if rules.reject_junk:
        junk = tuple(i.name for i, _ in incoming.side if is_junk(i, rules))
        if junk:
            return _refuse(reason=Reason.JUNK_ITEM, items=junk)
    return None


def _reserve(rules: TradeRules) -> dict[str, int]:
    reserve: dict[str, int] = {}
    wished = ((name, wish.quantity) for name, wish in rules.wishes.items())
    for name, count in (*rules.reserve.items(), *wished):
        reserve[fold(name)] = max(reserve.get(fold(name), 0), count)
    return reserve


def _withheld(
    giving: _Side, rules: TradeRules, inventory: Offer | None
) -> tuple[str, ...]:
    reserve = _reserve(rules)
    owned = (
        None
        if inventory is None
        else {fold(_name(item)): count for item, count in inventory.items()}
    )
    names = []
    for item, quantity in giving:
        kept = _held(item, reserve)
        short = bool(kept) and (owned is None or _held(item, owned) - quantity < kept)
        if short or _named(item, rules.keep):
            names.append(item.name)
    return tuple(names)


def _loses_for_a_wish(counted: _Side, rules: TradeRules) -> bool:
    return rules.allow_loss and any(_named(i, rules.wishlist) for i, _ in counted)


def _assess(
    giving: _Side,
    counted: _Side,
    give_medals: int,
    receive_medals: int,
    rules: TradeRules,
    loss_budget: float | None,
) -> tuple[Decision, Reason | None]:
    given = appraise(giving) + give_medals
    received = appraise(counted, receive_medals)
    give_demand = side_demand(giving, appraise([], give_medals))
    receive_demand = side_demand(counted, appraise([], receive_medals))
    base = rules.min_profit_percent
    with_demand = base + demand_adjustment(give_demand, receive_demand, rules)
    loses = _loses_for_a_wish(counted, rules)
    if loses:
        required = min(base, -rules.max_loss_percent)
    else:
        required = with_demand + split_penalty(
            sum(quantity for _, quantity in giving),
            sum(quantity for _, quantity in counted),
            rules,
        )
    gift = not giving and not give_medals
    numbers = Decision(
        action=Action.ACCEPT,
        reason=Reason.OK,
        trade=TradeResult(given=given, received=received),
        required_percent=None if gift else round(required, 2),
        give_demand=give_demand,
        receive_demand=receive_demand,
    )

    def reaches(percent: float) -> bool:
        return received * 100 >= given * (100 + percent) - 1e-6

    if not reaches(base) and not loses and required >= base:
        return numbers, Reason.LOW_PROFIT
    if not loses and base < HUGE_WIN_PERCENT <= required and reaches(HUGE_WIN_PERCENT):
        return numbers, None
    if not reaches(required):
        if loses:
            return numbers, Reason.LOSS_LIMIT
        if required < base:
            return numbers, Reason.LOW_PROFIT
        missed_demand = not reaches(with_demand)
        return numbers, Reason.DEMAND_DROP if missed_demand else Reason.SPLIT
    caps = (rules.max_loss_value if loses else None, loss_budget)
    if any(cap is not None and given - received > cap + 1e-6 for cap in caps):
        return numbers, Reason.LOSS_LIMIT
    return numbers, None


def _too_good(numbers: Decision, rules: TradeRules) -> bool:
    percent = numbers.trade.profit_percent if numbers.trade else None
    most = rules.max_profit_percent
    return most is not None and percent is not None and percent > most


class Judge:
    """
    Judges and builds offers from whatever can look item prices up.

    :meth:`~wttd.WttdClient.decide_trade` uses it with live prices and
    :class:`~wttd.TradeBot` with cached ones.

    :param find: Returns the item of a name, or raises
        :class:`~wttd.ItemNotFoundError`.
    :param history: Returns the whole price history of an item.
    :param is_stale: Whether the price of an item is too old to rely on.

    **Usage**

    .. code-block:: python

        from wttd import TradeRules, WttdClient
        from wttd.trading import Judge

        with WttdClient() as wttd:
            judge = Judge(wttd.find, wttd.price_history)
            decision = judge.decide({"BTR-80": 1}, {"Ice Lake": 1}, rules=TradeRules())
            print(decision.action)
    """

    def __init__(
        self,
        find: Callable[[str], Item],
        history: Callable[[Item], Sequence[PricePoint]],
        is_stale: Callable[[Item], bool] = lambda item: False,
    ) -> None:
        self._find = find
        self._history = history
        self._is_stale = is_stale

    def decide(
        self,
        give: Offer,
        receive: Offer,
        *,
        give_medals: int = 0,
        receive_medals: int = 0,
        rules: TradeRules | None = None,
        inventory: Offer | None = None,
        loss_budget: float | None = None,
    ) -> Decision:
        """
        Say whether to take an offer.

        :param give: What you hand over, as ``{item: quantity}``.
        :param receive: What you get, in the same form.
        :param give_medals: Medals on your side.
        :param receive_medals: Medals on the other side.
        :param rules: Your settings.
        :param inventory: Everything you own. With it, spare copies above
            ``reserve`` and wishlist quantities may be given.
        :param loss_budget: The most this trade may lose in medals, if limited.
        :return: ``accept``, ``decline`` or ``review`` with the reason.
        :raises ValueError: If a quantity is below 1 or medals are negative.
        :raises WttdError: If a price cannot be obtained at all.

        **Usage**

        .. code-block:: python

            from wttd import WttdClient
            from wttd.trading import Judge

            with WttdClient() as wttd:
                judge = Judge(wttd.find, wttd.price_history)
                print(judge.decide({"BTR-80": 1}, {"Ice Lake": 1}).reason)
        """
        rules = rules or TradeRules()
        check_offer(give.values(), give_medals)
        check_offer(receive.values(), receive_medals)
        if not receive and not receive_medals:
            return _refuse(reason=Reason.EMPTY_OFFER)
        incoming = self._lookup(receive)
        if refusal := _barred(incoming, rules):
            return refusal
        outgoing = self._lookup(give)
        if names := _withheld(outgoing.side, rules, inventory):
            return _refuse(reason=Reason.PROTECTED_ITEM, items=names)
        if problem := _problem(outgoing, _Lookup(stale=incoming.stale)):
            return problem
        priced = [(i, n) for i, n in incoming.side if i.value is not None]
        answer = self._weigh(
            outgoing.side, priced, give_medals, receive_medals, rules, loss_budget
        )
        if answer.action is Action.ACCEPT and (give or give_medals):
            answer = self._second_thoughts(
                answer,
                outgoing.side,
                priced,
                give_medals,
                receive_medals,
                rules,
                loss_budget,
            )
        if blind := _problem(incoming):
            filtered = bool(rules.accept_rarities or rules.accept_types)
            if answer.action is not Action.ACCEPT or (incoming.unknown and filtered):
                return blind
        return answer

    def suggest(
        self,
        inventory: Offer,
        receive: Offer,
        *,
        receive_medals: int = 0,
        rules: TradeRules | None = None,
        tried: Sequence[Offer] = (),
        medals: int = 0,
        least_percent: float | None = None,
        refused_value: float | None = None,
        loss_budget: float | None = None,
    ) -> Decision:
        """
        Pick what to offer for the other side's items.

        :param inventory: Everything you own, as ``{item: quantity}``.
        :param receive: What you want for it.
        :param receive_medals: Medals on the other side.
        :param rules: Your settings.
        :param tried: Offers already made or shown. They are not repeated.
        :param medals: Medals you have, used according to
            ``rules.medal_percent``.
        :param least_percent: Smallest offer, as a share of the most you would
            pay; ``rules.min_offer_percent`` if omitted.
        :param refused_value: Worth of an offer refused before. The new one gives
            ``rules.raise_percent`` more if it can.
        :param loss_budget: The most this trade may lose in medals, if limited.
        :return: ``offer`` with the items in ``give`` and ``give_medals``, or a
            refusal.
        :raises ValueError: If a quantity or a number of medals is out of range.
        :raises WttdError: If a price cannot be obtained at all.

        **Usage**

        .. code-block:: python

            from wttd import WttdClient
            from wttd.trading import Judge

            with WttdClient() as wttd:
                judge = Judge(wttd.find, wttd.price_history)
                print(judge.suggest({"Money": 4}, {"Ice Lake": 1}).give)
        """
        rules = rules or TradeRules()
        share = rules.min_offer_percent if least_percent is None else least_percent
        check_offer(receive.values(), receive_medals)
        check_offer((), medals)
        if any(quantity < 0 for quantity in inventory.values()):
            raise ValueError("inventory quantities must not be negative")
        if not receive and not receive_medals:
            return _refuse(reason=Reason.EMPTY_OFFER)
        incoming = self._lookup(receive)
        if refusal := _barred(incoming, rules):
            return refusal
        if problem := _problem(_Lookup(stale=incoming.stale)):
            return problem
        priced = [(i, n) for i, n in incoming.side if i.value is not None]
        if blind := _problem(incoming):
            wanted = {fold(name) for name in rules.wishlist}
            unclear = {fold(name) for name in (*incoming.unknown, *incoming.unpriced)}
            if (not priced and not receive_medals) or unclear & wanted:
                return blind
        junk = [(i, n) for i, n in priced if is_junk(i, rules)]
        counted = [pair for pair in priced if pair not in junk]
        if junk and not counted and not receive_medals:
            names = tuple(item.name for item, _ in junk)
            return _refuse(reason=Reason.JUNK_ITEM, items=names)
        filler = [p for p in counted if is_random_skin(p[0], rules)]
        if filler and len(filler) == len(counted) and not receive_medals:
            return _refuse(reason=Reason.SKINS_ONLY)
        if filler and skin_problem(counted, rules):
            counted = [pair for pair in counted if pair not in filler]
        if not rules.allow_review and (doubt := self._doubtful_items(counted, rules)):
            counted = [(i, n) for i, n in counted if i.name not in doubt[1]]
            if not counted and not receive_medals:
                return _refuse(reason=doubt[0], items=doubt[1])

        stock, skipped = self._stock(inventory, incoming.side, counted, rules)
        seen = {
            _signature([(i.name, n) for i, n in self._lookup(offer).side])
            for offer in tried
        }
        received = appraise(counted, receive_medals)
        floor = received * 100 / (100 + rules.start_profit_percent)
        copies = any(n > 1 and _named(i, rules.wishlist) for i, n in counted)
        spare = sum((s.item.value or 0) * s.spare for s in stock)
        if rules.medal_percent:
            spare += appraise([], medals)
        if copies and spare < floor:
            return _refuse(reason=Reason.NOT_ENOUGH, skipped=skipped)

        ceiling = self._ceiling(counted, received, rules, loss_budget)
        if refused_value is not None:
            floor = max(floor, refused_value * (1 + rules.raise_percent / 100))
        if rules.medal_percent and medals:
            lost = rules.medal_percent / 100 * (1 / _MEDALS_ARRIVE - 1)
            floor = min(floor, max(0.0, ceiling / (1 + lost) - 1))
        paid = 0
        if rules.medal_percent and medals:
            paid = min(medals, _medals_for(floor * rules.medal_percent / 100))
        if rules.medal_percent >= 100 and paid:
            answer = self._in_medals(
                inventory,
                incoming.side,
                counted,
                floor,
                medals,
                receive_medals,
                rules,
                loss_budget,
            )
            if answer and _signature(list(answer.give.items())) not in seen:
                return replace(answer, skipped=skipped)
        worth = appraise([], paid)

        paying: list[tuple[Candidate, Decision]] = []
        for_vehicle = rules.limit_skins and any(not is_skin(i) for i, _ in counted)
        offers = candidate_offers(
            stock,
            self._limit(stock, ceiling, paid),
            TRADE_SLOTS,
            len(seen) + 2 if seen else 1,
            for_vehicle,
            rules.max_offer_items,
        )
        for candidate in offers:
            units = _count(candidate)
            if for_vehicle and too_many_skins(candidate.skins, units, rules):
                continue
            numbers, shortfall = _assess(
                candidate.items, counted, paid, receive_medals, rules, loss_budget
            )
            if shortfall or self._padded(counted, receive_medals, numbers, rules):
                continue
            if _too_good(numbers, rules):
                continue
            if _signature([(i.name, n) for i, n in candidate.items]) not in seen:
                paying.append((candidate, numbers))

        most = received * 100 / (100 + max(0.0, rules.min_profit_percent))
        least = most * share / 100 - worth
        paying = [p for p in paying if p[0].value >= least]
        if not paying:
            return _refuse(reason=Reason.NO_OFFER, skipped=skipped)
        best, numbers = self._cheapest(paying, floor - worth, received, received - paid)
        return replace(
            numbers,
            action=Action.OFFER,
            give={item.name: quantity for item, quantity in best.items},
            give_medals=paid,
            skipped=skipped,
        )

    def gift(
        self,
        inventory: Offer,
        receive: Offer,
        *,
        receive_medals: int = 0,
        rules: TradeRules | None = None,
    ) -> Decision | None:
        """
        Tell whether an offer is worth far more than you can pay.

        :param inventory: Everything you own, as ``{item: quantity}``.
        :param receive: What the other side offers.
        :param receive_medals: Medals on the other side.
        :param rules: Your settings.
        :return: ``None`` if it is not a gift. Otherwise ``offer`` with a cheap
            skin to send along, or ``decline`` if ``rules.accept_gifts`` is off.
        :raises WttdError: If a price cannot be obtained at all.

        **Usage**

        .. code-block:: python

            from wttd import WttdClient
            from wttd.trading import Judge

            with WttdClient() as wttd:
                judge = Judge(wttd.find, wttd.price_history)
                print(judge.gift({"BTR-80": 1}, {"F-35G Lightning II": 1}))
        """
        rules = rules or TradeRules()
        check_offer(receive.values(), receive_medals)
        incoming = self._lookup(receive)
        if _barred(incoming, rules) or incoming.stale:
            return None
        counted = [
            (i, n) for i, n in incoming.side if i.value and not is_junk(i, rules)
        ]
        received = appraise(counted, receive_medals)
        stock, _ = self._spare(inventory, incoming.side, rules)
        spare = sum((s.item.value or 0) * s.spare for s in stock)
        if not received or spare * 100 >= received * rules.gift_below_percent:
            return None
        if not rules.accept_gifts:
            return _refuse(reason=Reason.GIFT)
        token = self._token(inventory, incoming.side, rules)
        if token is None and stock:
            token = min((s.item for s in stock), key=lambda item: item.value or 0)
        give = [(token, 1)] if token else []
        return Decision(
            action=Action.OFFER,
            reason=Reason.GIFT,
            trade=TradeResult(given=appraise(give), received=received),
            give={item.name: quantity for item, quantity in give},
        )

    def _lookup(self, offer: Offer) -> _Lookup:
        found = _Lookup()
        for reference, quantity in offer.items():
            try:
                item = (
                    reference if isinstance(reference, Item) else self._find(reference)
                )
            except ItemNotFoundError as error:
                found.unknown.append(error.name)
                found.suggestions.extend(error.suggestions)
                continue
            if item.value is None:
                found.unpriced.append(item.name)
            elif self._is_stale(item):
                found.stale.append(item.name)
            found.side.append((item, quantity))
        return found

    def _weigh(
        self,
        giving: _Side,
        receiving: _Side,
        give_medals: int,
        receive_medals: int,
        rules: TradeRules,
        loss_budget: float | None,
    ) -> Decision:
        junk = [(i, n) for i, n in receiving if is_junk(i, rules)]
        counted = [pair for pair in receiving if pair not in junk]
        if junk and not counted and not receive_medals:
            names = tuple(item.name for item, _ in junk)
            return _refuse(reason=Reason.JUNK_ITEM, items=names)
        filler = [p for p in counted if is_random_skin(p[0], rules)]
        if filler and len(filler) == len(counted) and not receive_medals:
            return _refuse(reason=Reason.SKINS_ONLY)
        numbers, shortfall = _assess(
            giving, counted, give_medals, receive_medals, rules, loss_budget
        )
        if not giving and not give_medals:
            if rules.accept_gifts:
                return numbers
            return replace(numbers, action=Action.DECLINE, reason=Reason.GIFT)
        if shortfall in (Reason.SPLIT, Reason.DEMAND_DROP):
            best_first = sorted(counted, key=lambda pair: -(pair[0].value or 0))
            for size in range(len(best_first)):
                part, missing = _assess(
                    giving,
                    best_first[:size],
                    give_medals,
                    receive_medals,
                    rules,
                    loss_budget,
                )
                if not missing:
                    required = part.required_percent
                    numbers = replace(numbers, required_percent=required)
                    shortfall = None
                    break
        percent = numbers.trade.profit_percent if numbers.trade else None
        if not shortfall and percent is not None and percent >= HUGE_WIN_PERCENT:
            return numbers
        if not shortfall and filler:
            shortfall = self._skin_shortfall(
                giving,
                [pair for pair in counted if pair not in filler],
                filler,
                give_medals,
                receive_medals,
                rules,
                loss_budget,
            )
        if shortfall:
            return replace(numbers, action=Action.DECLINE, reason=shortfall)
        return numbers

    def _skin_shortfall(
        self,
        giving: _Side,
        solid: _Side,
        filler: _Side,
        give_medals: int,
        receive_medals: int,
        rules: TradeRules,
        loss_budget: float | None,
    ) -> Reason | None:
        found = None
        skins = [item for item, count in filler for _ in range(count)]
        skins.sort(key=lambda item: item.value or 0, reverse=True)
        for size in range(len(skins), -1, -1):
            part = [*solid, *((item, 1) for item in skins[:size])]
            numbers, missing = _assess(
                giving, part, give_medals, receive_medals, rules, loss_budget
            )
            if missing in (Reason.LOW_PROFIT, Reason.LOSS_LIMIT):
                break
            problem = skin_problem(part, rules)
            if not problem and self._padded(part, receive_medals, numbers, rules):
                problem = Reason.SKIN_PADDING
            if not problem and (not missing or size == len(skins)):
                return None
            found = found or problem
        return found

    def _spare(
        self, inventory: Offer, receiving: _Side, rules: TradeRules
    ) -> tuple[list[Stock], tuple[str, ...]]:
        excluded = {*rules.keep, *(item.name for item, _ in receiving)}
        folded = {fold(name) for name in excluded}
        owned: dict[Item, int] = {}
        skipped: list[str] = []
        for reference, quantity in inventory.items():
            if not quantity or fold(_name(reference)) in folded:
                continue
            found = self._lookup({reference: quantity})
            if found.unknown or found.unpriced or found.stale:
                skipped.append(_name(reference))
                continue
            item = found.side[0][0]
            if item.value and not _named(item, excluded):
                owned[item] = owned.get(item, 0) + quantity
        reserve = _reserve(rules)
        order = [fold(name).removesuffix("s") for name in rules.give_first]
        stock = []
        for item, count in owned.items():
            spare = count - _held(item, reserve)
            section = fold(item.type).removesuffix("s")
            rank = order.index(section) if section in order else len(order)
            if spare > 0:
                stock.append(Stock(item, spare, count, rank))
        return stock, tuple(skipped)

    def _stock(
        self, inventory: Offer, receiving: _Side, counted: _Side, rules: TradeRules
    ) -> tuple[list[Stock], tuple[str, ...]]:
        stock, skipped = self._spare(inventory, receiving, rules)
        if rules.limit_skins and any(not is_skin(item) for item, _ in counted):
            stock = [s for s in stock if not is_cheap_skin(s.item, rules)]
        return stock, skipped

    def _token(
        self, inventory: Offer, receiving: _Side, rules: TradeRules
    ) -> Item | None:
        stock, _ = self._spare(inventory, receiving, rules)
        skins = [
            s.item
            for s in stock
            if is_skin(s.item) and fold(s.item.rarity) not in _KEPT_RARITIES
        ]
        return min(skins, key=lambda item: item.value or 0, default=None)

    def _in_medals(
        self,
        inventory: Offer,
        receiving: _Side,
        counted: _Side,
        target: float,
        medals: int,
        receive_medals: int,
        rules: TradeRules,
        loss_budget: float | None,
    ) -> Decision | None:
        token = self._token(inventory, receiving, rules)
        value = (token.value or 0) if token else 0
        paid = _medals_for(target - value)
        if paid > medals:
            return None
        give = [(token, 1)] if token else []
        numbers, shortfall = _assess(
            give, counted, paid, receive_medals, rules, loss_budget
        )
        if shortfall or _too_good(numbers, rules):
            return None
        return replace(
            numbers,
            action=Action.OFFER,
            give={item.name: quantity for item, quantity in give},
            give_medals=paid,
        )

    def _ceiling(
        self,
        counted: _Side,
        received: float,
        rules: TradeRules,
        loss_budget: float | None,
    ) -> float:
        least = rules.min_profit_percent
        caps = [math.inf]
        if _loses_for_a_wish(counted, rules):
            least = min(least, -rules.max_loss_percent)
            if rules.max_loss_value is not None:
                caps.append(received + rules.max_loss_value)
        elif rules.use_demand:
            least -= rules.demand_gain_discount_percent
        if least > -100:
            caps.append(received * 100 / (100 + least))
        if loss_budget is not None:
            caps.append(received + loss_budget)
        return min(caps)

    def _limit(self, stock: list[Stock], ceiling: float, paid: int) -> float:
        total = sum((s.item.value or 0) * s.spare for s in stock)
        return max(0.0, min(total, ceiling + 1 - paid))

    def _cheapest(
        self,
        paying: list[tuple[Candidate, Decision]],
        floor: float,
        received: float,
        ceiling: float,
    ) -> tuple[Candidate, Decision]:
        band = max(1.0, received * _SAME_PRICE)

        def turn(candidate: Candidate) -> int:
            return int(candidate.penalty / band)

        enough = [p for p in paying if p[0].value >= floor]
        if enough:
            best, _ = min(
                enough,
                key=lambda p: (
                    turn(p[0]),
                    p[0].skins,
                    int(p[0].value / band),
                    -p[0].skin_value,
                    p[0].last_copies,
                    _count(p[0]),
                    p[0].value,
                    p[1].give_demand or 0,
                ),
            )
            most = min(best.value + band, max(best.value, ceiling))
            alike = [
                p
                for p in enough
                if p[0].value <= most
                and turn(p[0]) <= turn(best)
                and p[0].skins <= best.skins
                and p[0].last_copies <= best.last_copies
            ]
            return min(
                alike,
                key=lambda p: (
                    turn(p[0]),
                    p[0].skins,
                    -p[0].skin_value,
                    p[0].last_copies,
                    _stacking(p[0]),
                    p[0].value,
                    p[1].give_demand or 0,
                ),
            )
        top = max(p[0].value for p in paying)
        close = [p for p in paying if p[0].value >= top - band]
        return min(
            close,
            key=lambda p: (
                turn(p[0]),
                p[0].skins,
                p[0].last_copies,
                _stacking(p[0]),
                -p[0].value,
                p[1].give_demand or 0,
            ),
        )

    def _second_thoughts(
        self,
        numbers: Decision,
        giving: _Side,
        receiving: _Side,
        give_medals: int,
        receive_medals: int,
        rules: TradeRules,
        loss_budget: float | None,
    ) -> Decision:
        doubt = self._doubtful_items(receiving, rules)
        if doubt:
            solid = [(i, n) for i, n in receiving if i.name not in doubt[1]]
            if solid or receive_medals:
                without = self._weigh(
                    giving, solid, give_medals, receive_medals, rules, loss_budget
                )
                if without.action is Action.ACCEPT:
                    doubt = None
        if doubt is None and _too_good(numbers, rules):
            doubt = Reason.PROFIT_TOO_HIGH, ()
        if doubt is None:
            return numbers
        action = Action.REVIEW if rules.allow_review else Action.DECLINE
        return replace(numbers, action=action, reason=doubt[0], items=doubt[1])

    def _doubtful_items(
        self, counted: _Side, rules: TradeRules
    ) -> tuple[Reason, tuple[str, ...]] | None:
        items = [item for item, _ in counted if not is_junk(item, rules)]
        if not rules.accept_unrated:
            unrated = tuple(
                item.name
                for item in items
                if not item.demand and not _named(item, rules.wishlist)
            )
            if unrated:
                return Reason.UNRATED_DEMAND, unrated
        most = rules.max_price_swing_percent
        if most is not None:
            unstable = tuple(item.name for item in items if self._swing(item) > most)
            if unstable:
                return Reason.PRICE_UNSTABLE, unstable
        return None

    def _swing(self, item: Item) -> float:
        now = datetime.now(UTC)
        usual = typical_price(self._history(item), now - _USUAL_PERIOD, now)
        if not usual or item.value is None:
            return 0.0
        return abs(item.value - usual) / usual * 100

    def _padded(
        self,
        receiving: _Side,
        receive_medals: int,
        numbers: Decision,
        rules: TradeRules,
    ) -> bool:
        if numbers.trade is None:
            return False
        medals = appraise([], receive_medals)
        return skin_padding(receiving, medals, numbers.trade.given, rules)
