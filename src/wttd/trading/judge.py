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
    Candidate,
    Stock,
    appraise,
    candidate_offers,
    check_offer,
    demand_adjustment,
    fold,
    is_cheap_skin,
    is_junk,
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
# Prices this close, as a share of what you receive, count as equal.
_SAME_PRICE = 0.02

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


def _signature(offer: Sequence[tuple[str, int]]) -> _Signature:
    return frozenset((fold(name), count) for name, count in offer)


def _count(candidate: Candidate) -> int:
    return sum(quantity for _, quantity in candidate.items)


def _stacking(candidate: Candidate) -> tuple[bool, int, int]:
    # Lower is better: not one pile of a single item, then the most extra
    # copies, then fewer items.
    units, kinds = _count(candidate), len(candidate.items)
    return kinds == 1 and units > 1, kinds - units, units


def _problem(*lookups: _Lookup) -> Decision | None:
    # What cannot be priced is for a person to judge, never counted as 0.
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


def _composition(incoming: _Lookup, rules: TradeRules) -> Decision | None:
    # What makes the other side unacceptable at any price.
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
    # An unknown item may be the vehicle that would balance the skins.
    if not incoming.unknown and (reason := skin_problem(incoming.side, rules)):
        return _refuse(reason=reason)
    return None


def _counted(receiving: _Side, rules: TradeRules) -> _Side:
    # With a wishlist item on offer, only what was wished for has a value, every
    # copy of it.
    if rules.count_unwanted_items:
        return receiving
    wished = [(i, n) for i, n in receiving if _named(i, rules.wishlist)]
    return wished or receiving


def _loss_allowed(counted: _Side, rules: TradeRules) -> bool:
    return rules.allow_loss and any(_named(i, rules.wishlist) for i, _ in counted)


def _assess(
    giving: _Side,
    counted: _Side,
    give_medals: int,
    receive_medals: int,
    rules: TradeRules,
    loss_budget: float | None,
) -> tuple[Decision, Reason | None]:
    # The price side of a trade: the numbers, and why it does not pay if so.
    trade = TradeResult(
        given=appraise(giving, give_medals),
        received=appraise(counted, receive_medals),
    )
    give_demand = side_demand(giving, appraise([], give_medals))
    receive_demand = side_demand(counted, appraise([], receive_medals))
    gift = not giving and not give_medals
    base = rules.min_profit_percent
    with_demand = base + demand_adjustment(rules, give_demand, receive_demand)
    given_count = sum(quantity for _, quantity in giving)
    received_count = sum(quantity for _, quantity in counted)
    loss_mode = _loss_allowed(counted, rules)
    if loss_mode:
        required = -rules.max_loss_percent
    else:
        penalty = split_penalty(rules, given_count, received_count)
        required = round(with_demand + penalty, 2)
    numbers = Decision(
        action=Action.ACCEPT,
        reason=Reason.OK,
        trade=trade,
        required_percent=None if gift else required,
        give_demand=give_demand,
        receive_demand=receive_demand,
    )
    percent = trade.profit_percent
    if percent is not None:
        # Keeps 57 out of 100 from counting as 56.99999999999999.
        percent = round(percent, 6)
        if percent < required:
            if loss_mode:
                return numbers, Reason.LOSS_LIMIT
            if percent < base:
                return numbers, Reason.LOW_PROFIT
            if percent < round(with_demand, 6):
                return numbers, Reason.DEMAND_DROP
            return numbers, Reason.SPLIT
    loss = -trade.profit
    most = rules.max_loss_value if loss_mode else None
    if loss > 0 and any(cap is not None and loss > cap for cap in (most, loss_budget)):
        return numbers, Reason.LOSS_LIMIT
    return numbers, None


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
        history: Callable[[Item], list[PricePoint]],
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
        loss_budget: float | None = None,
    ) -> Decision:
        """
        Say whether to take an offer.

        :param give: What you hand over, as ``{item: quantity}``.
        :param receive: What you get, in the same form.
        :param give_medals: Medals on your side.
        :param receive_medals: Medals on the other side.
        :param rules: Your settings.
        :param loss_budget: The most this trade may lose, if limited.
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
        if refusal := _composition(incoming, rules):
            return refusal
        outgoing = self._lookup(give)
        protected = {*rules.keep, *rules.wishlist}
        if names := tuple(i.name for i, _ in outgoing.side if _named(i, protected)):
            return _refuse(reason=Reason.PROTECTED_ITEM, items=names)
        if problem := _problem(incoming, outgoing):
            return problem
        counted = _counted(incoming.side, rules)
        numbers, shortfall = _assess(
            outgoing.side, counted, give_medals, receive_medals, rules, loss_budget
        )
        if not shortfall and self._padded(
            incoming.side, receive_medals, numbers, rules
        ):
            shortfall = Reason.SKIN_PADDING
        if shortfall:
            return replace(numbers, action=Action.DECLINE, reason=shortfall)
        gift = not give and not give_medals
        return self._second_thoughts(numbers, counted, gift, rules)

    def suggest(
        self,
        inventory: Offer,
        receive: Offer,
        *,
        receive_medals: int = 0,
        rules: TradeRules | None = None,
        tried: Sequence[Offer] = (),
        escalate: bool = True,
        loss_budget: float | None = None,
    ) -> Decision:
        """
        Pick what to offer for the other side's items.

        :param inventory: Everything you own, as ``{item: quantity}``.
        :param receive: What you want for it.
        :param receive_medals: Medals on the other side.
        :param rules: Your settings.
        :param tried: Offers already made, oldest first. They are not repeated.
        :param escalate: Give at least as much as the last offer in ``tried``.
        :param loss_budget: The most this trade may lose, if limited.
        :return: ``offer`` with the items in ``give``, or a refusal.
        :raises ValueError: If a quantity is out of range.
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
        check_offer(receive.values(), receive_medals)
        if any(quantity < 0 for quantity in inventory.values()):
            raise ValueError("inventory quantities must not be negative")
        if not receive and not receive_medals:
            return _refuse(reason=Reason.EMPTY_OFFER)
        incoming = self._lookup(receive)
        if refusal := _composition(incoming, rules):
            return refusal
        if problem := _problem(incoming):
            return problem
        counted = _counted(incoming.side, rules)
        stock, skipped = self._stock(inventory, incoming.side, counted, rules)
        made = [self._lookup(offer).side for offer in tried]
        seen = {_signature([(i.name, n) for i, n in side]) for side in made}
        previous = appraise([(i, n) for i, n in made[-1] if i.value]) if made else None

        received = appraise(counted, receive_medals)
        floor = received * 100 / (100 + rules.start_profit_percent)
        # Extra copies of a wish are only taken if you can pay for all of them.
        copies = any(n > 1 and _named(i, rules.wishlist) for i, n in counted)
        if copies and sum((s.item.value or 0) * s.spare for s in stock) < floor:
            return _refuse(reason=Reason.NOT_ENOUGH, skipped=skipped)
        limit = self._limit(stock, counted, received, rules, loss_budget)
        paying: list[tuple[Candidate, Decision]] = []
        # For a vehicle, skins only fill a gap: the same limits as for theirs.
        for_vehicle = rules.limit_skins and any(not is_skin(i) for i, _ in counted)
        # After refusals, more offers of each price are needed to find a new one.
        variety = len(seen) + 2 if seen else 1
        offers = candidate_offers(stock, limit, TRADE_SLOTS, variety, for_vehicle)
        for candidate in offers:
            units = sum(quantity for _, quantity in candidate.items)
            if for_vehicle and too_many_skins(candidate.skins, units, rules):
                continue
            numbers, shortfall = _assess(
                candidate.items, counted, 0, receive_medals, rules, loss_budget
            )
            trade = numbers.trade
            if shortfall or trade is None:
                continue
            if self._padded(incoming.side, receive_medals, numbers, rules):
                continue
            if _signature([(i.name, n) for i, n in candidate.items]) not in seen:
                paying.append((candidate, numbers))

        # A token offer would only be refused.
        most = received * 100 / (100 + max(0.0, rules.min_profit_percent))
        least = most * rules.min_offer_percent / 100
        paying = [p for p in paying if p[0].value >= least]
        if escalate and previous is not None:
            # After a refusal: as much as before or a little more, never less.
            paying = [p for p in paying if p[0].value >= previous]
            raised = previous * (1 + rules.raise_percent / 100)
            paying = [p for p in paying if p[0].value >= raised] or paying
            floor = previous
        if not paying:
            return _refuse(reason=Reason.NO_OFFER, skipped=skipped)
        best, numbers = self._cheapest(paying, floor, received)
        answer = self._second_thoughts(numbers, counted, False, rules)
        if answer.action is not Action.ACCEPT:
            return replace(answer, skipped=skipped)
        return replace(
            answer,
            action=Action.OFFER,
            give={item.name: quantity for item, quantity in best.items},
            skipped=skipped,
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

    def _stock(
        self, inventory: Offer, receiving: _Side, counted: _Side, rules: TradeRules
    ) -> tuple[list[Stock], tuple[str, ...]]:
        # What may be offered, and the names that could not be used.
        excluded = {*rules.keep, *rules.wishlist, *(i.name for i, _ in receiving)}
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
        reserve = {fold(name): count for name, count in rules.reserve.items()}
        # For a vehicle, cheap skins are no part of a serious offer.
        for_vehicle = rules.limit_skins and any(not is_skin(i) for i, _ in counted)
        stock = []
        for item, count in owned.items():
            spare = count - reserve.get(fold(item.name), 0)
            if spare > 0 and not (for_vehicle and is_cheap_skin(item, rules)):
                stock.append(Stock(item, spare, count))
        return stock, tuple(skipped)

    def _limit(
        self,
        stock: list[Stock],
        counted: _Side,
        received: float,
        rules: TradeRules,
        loss_budget: float | None,
    ) -> float:
        # No offer above this value can satisfy the rules.
        total = sum((s.item.value or 0) * s.spare for s in stock)
        caps = [total]
        if _loss_allowed(counted, rules):
            caps.append(received * 100 / (100 - rules.max_loss_percent) + 1)
            if rules.max_loss_value is not None:
                caps.append(received + rules.max_loss_value + 1)
        else:
            floor = 100 + rules.min_profit_percent - rules.demand_gain_discount_percent
            if floor > 0:
                caps.append(received * 100 / floor + 1)
        if loss_budget is not None:
            caps.append(received + loss_budget + 1)
        return min(caps)

    def _cheapest(
        self,
        paying: list[tuple[Candidate, Decision]],
        floor: float,
        received: float,
    ) -> tuple[Candidate, Decision]:
        # The cheapest offer that is still worth making: skins only if needed,
        # then duplicates before last copies. At about that price, several
        # copies of an item are better than all different ones.
        band = max(1.0, received * _SAME_PRICE)

        enough = [p for p in paying if p[0].value >= floor]
        if enough:
            best, _ = min(
                enough,
                key=lambda p: (
                    p[0].skins,
                    int(p[0].value / band),
                    -p[0].skin_value,
                    p[0].last_copies,
                    _count(p[0]),
                    p[0].value,
                    p[1].give_demand or 0,
                ),
            )
            # Paying a little more for that must not turn into a loss.
            most = min(best.value + band, max(best.value, received))
            alike = [
                p
                for p in enough
                if p[0].value <= most
                and p[0].skins <= best.skins
                and p[0].last_copies <= best.last_copies
            ]
            return min(
                alike,
                key=lambda p: (
                    p[0].skins,
                    -p[0].skin_value,
                    p[0].last_copies,
                    _stacking(p[0]),
                    p[0].value,
                    p[1].give_demand or 0,
                ),
            )
        # Nothing reaches the floor: come as close to it as possible.
        most = max(p[0].value for p in paying)
        close = [p for p in paying if p[0].value >= most - band]
        return min(
            close,
            key=lambda p: (
                p[0].skins,
                p[0].last_copies,
                _stacking(p[0]),
                -p[0].value,
                p[1].give_demand or 0,
            ),
        )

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

    def _second_thoughts(
        self, numbers: Decision, counted: _Side, gift: bool, rules: TradeRules
    ) -> Decision:
        # Why an offer that pays enough should still not be taken blindly.
        doubt = self._doubt(numbers, counted, gift, rules)
        if doubt is None:
            return numbers
        action = Action.REVIEW if rules.allow_review else Action.DECLINE
        return replace(numbers, action=action, reason=doubt[0], items=doubt[1])

    def _doubt(
        self, numbers: Decision, counted: _Side, gift: bool, rules: TradeRules
    ) -> tuple[Reason, tuple[str, ...]] | None:
        if gift:
            return None if rules.accept_gifts else (Reason.GIFT, ())
        unrated = tuple(
            item.name
            for item, _ in counted
            if not item.demand and not _named(item, rules.wishlist)
        )
        if unrated and rules.use_demand and not rules.accept_unrated:
            return Reason.UNRATED_DEMAND, unrated
        percent = numbers.trade.profit_percent if numbers.trade else None
        most = rules.max_profit_percent
        if most is not None and percent is not None and percent > most:
            return Reason.PROFIT_TOO_HIGH, ()
        swing = rules.max_price_swing_percent
        if swing is not None:
            now = datetime.now(UTC)
            names = tuple(
                item.name for item, _ in counted if self._swing(item, now) > swing
            )
            if names:
                return Reason.PRICE_UNSTABLE, names
        return None

    def _swing(self, item: Item, now: datetime) -> float:
        # Percent between today's price and the usual one.
        usual = typical_price(self._history(item), now - _USUAL_PERIOD, now)
        if not usual or item.value is None:
            return 0.0
        return abs(item.value - usual) / usual * 100
