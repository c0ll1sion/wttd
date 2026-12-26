import json
import logging
import threading
import time
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any

from ..enums import Action, Command, Reason
from ..exceptions import ItemNotFoundError, WttdError
from ..types import (
    BotSettings,
    Decision,
    Step,
    TradeRules,
    TradeWindow,
    Wish,
)
from ..utils import HUGE_WIN_PERCENT, check_offer, fold, is_junk, is_random_skin
from .judge import Judge
from .price_book import PRICE_AGE, PriceBook

_READY_PRICE_AGE = 60.0
_PRICE_RETRIES = 2
_REVIEW_TIMEOUT = 60.0
_REQUEST_COOLDOWN = 10.0
_REFUSAL_MEMORY = 3600.0
_STALE_TIMEOUT = 30.0
_MAX_OFFERS = 10
_OPTIONS = 3
_PROFIT_CANDIDATES = 10
_PRICE_REASONS = {
    Reason.LOW_PROFIT,
    Reason.DEMAND_DROP,
    Reason.SPLIT,
    Reason.LOSS_LIMIT,
    Reason.SKIN_PADDING,
}
_INCOMPLETE_REASONS = {
    Reason.NO_OFFER,
    Reason.JUNK_ITEM,
    Reason.SKINS_ONLY,
    Reason.UNRATED_DEMAND,
    Reason.PRICE_UNSTABLE,
}

_Wanted = dict[str, tuple[str, int]]
_Basis = tuple[str, tuple[tuple[str, int], ...]]

_logger = logging.getLogger("wttd.trade")


def _log_record(record: dict[str, Any]) -> None:
    _logger.info(json.dumps(record))


@dataclass(frozen=True)
class _Refusal:
    count: int
    value: float
    at: float


@dataclass
class _Trade:
    id: str
    player: str
    inventory: dict[str, int]
    rules: TradeRules
    since: float
    seen: float
    medals: int = 0
    incoming: bool = False
    advise: bool = False
    requested: str | None = None
    targets: _Wanted = field(default_factory=dict)
    basis: _Basis | None = None
    offer: dict[str, int] | None = None
    offer_medals: int = 0
    offer_value: float = 0.0
    offers: list[dict[str, int]] = field(default_factory=list)
    offers_made: int = 0
    window: TradeWindow | None = None
    revision: int = 0
    changed_at: float = float("-inf")
    placed: bool = False
    approved: int | None = None
    asked: int | None = None
    unanswered: int | None = None
    reviewed: int | None = None
    failures: int = 0
    decision: Decision | None = None
    options: tuple[Decision, ...] = ()
    advice: Reason = Reason.OK
    advised: int | None = None


class TradeBot:
    """
    Runs one trade at a time for a trading script, without touching the game.

    The script reports what it sees and does what the returned
    :class:`~wttd.Step` says. Call :meth:`update` on every change of the trade
    window and also about twice a second, which is how timeouts happen. The bot
    remembers whom it asked lately, what was refused, what the session lost and
    what you still want.

    :param prices: Price cache to judge with.
    :param settings: How to trade; the defaults of
        :class:`~wttd.BotSettings` if omitted.
    :param log: Called with a record of every offer, verdict and outcome.
        By default they go to the ``wttd.trade`` logger as JSON.
    :param clock: Source of seconds for the timeouts.

    **Usage**

    .. code-block:: python

        from wttd import BotSettings, Command, PriceBook, TradeBot, TradeRules
        from wttd import WttdClient

        settings = BotSettings(rules=TradeRules(wishlist={"BTR-80": 1}))
        with WttdClient() as wttd:
            bot = TradeBot(PriceBook(wttd), settings)
            step = bot.open("SomePlayer", {"Money": 3}, target="BTR-80")
            if step.command is Command.PLACE:
                print("Put in:", step.give, step.give_medals)
    """

    def __init__(
        self,
        prices: PriceBook,
        settings: BotSettings | None = None,
        *,
        log: Callable[[dict[str, Any]], None] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._prices = prices
        self._log = log or _log_record
        self._clock = clock
        self._lock = threading.RLock()
        self._trade: _Trade | None = None
        self._cooled: dict[str, float] = {}
        self._refusals: dict[tuple[str, str], _Refusal] = {}
        self._session_loss = 0.0
        self._requested_at = float("-inf")
        self._acquired: dict[str, int] = {}
        self.configure(settings or BotSettings())

    @property
    def wishlist(self) -> dict[str, Wish]:
        """What is still wanted."""
        return dict(self._wishlist)

    @property
    def session_loss(self) -> float:
        """Medals lost in completed trades, without the profits."""
        return self._session_loss

    def configure(self, settings: BotSettings) -> None:
        """
        Change the settings, keeping everything the bot remembers.

        :param settings: The new settings.

        **Usage**

        .. code-block:: python

            from wttd import BotSettings, PriceBook, TradeBot, WttdClient

            with WttdClient() as wttd:
                bot = TradeBot(PriceBook(wttd))
                bot.configure(BotSettings(test_mode=True))
        """
        with self._lock:
            self._settings = settings
            self._wishlist = settings.rules.wishes.copy()

    def choose(
        self,
        players: Mapping[str, Mapping[str, int]],
        inventory: Mapping[str, int],
        *,
        medals: int = 0,
    ) -> Step:
        """
        Pick whom to send a trade request, and for which item.

        The wishlist item with the highest priority comes first, then the most
        valuable one, as long as your inventory can pay for it. With
        ``just_profit`` and nothing wished for in reach, an item in demand that
        can be had with a profit. Players asked lately are left alone.

        :param players: What each player on the server owns.
        :param inventory: Everything you own.
        :param medals: Medals you have.
        :return: ``request`` with the player and the target, or ``idle``.
        :raises ValueError: If a quantity is out of range.

        **Usage**

        .. code-block:: python

            from wttd import BotSettings, PriceBook, TradeBot, TradeRules
            from wttd import WttdClient

            settings = BotSettings(rules=TradeRules(wishlist={"BTR-80": 1}))
            with WttdClient() as wttd:
                bot = TradeBot(PriceBook(wttd), settings)
                step = bot.choose({"SomePlayer": {"BTR-80": 1}}, {"Money": 3})
                print(step.command, step.player, step.targets)
        """
        with self._lock:
            now = self._clock()
            self._drop_stale(now)
            if self._trade:
                return Step(command=Command.IDLE, reason=Reason.BUSY)
            if now - self._requested_at < _REQUEST_COOLDOWN:
                return Step(command=Command.IDLE, reason=Reason.COOLDOWN)
            try:
                found = self._target(players, dict(inventory), medals, now)
            except WttdError:
                return Step(command=Command.IDLE, reason=Reason.PRICES_UNAVAILABLE)
            if not found:
                return Step(command=Command.IDLE, reason=Reason.NOTHING_WANTED)
            player, name = found
            self._requested_at = self._cooled[player] = now
            self._log(
                {"time": _now(), "event": "request", "player": player, "item": name}
            )
            return Step(
                command=Command.REQUEST,
                reason=Reason.TARGET,
                player=player,
                targets=(name,),
            )

    def open(
        self,
        player: str,
        inventory: Mapping[str, int],
        target: str | None = None,
        *,
        medals: int = 0,
    ) -> Step:
        """
        Start a trade when its window opens.

        A window for another player, or one not reported for half a minute,
        replaces the trade that was open.

        :param player: Name of the other player.
        :param inventory: Everything you own.
        :param target: The item asked for, if you sent the request. Without it
            the other player asked you: the bot waits for their items and, with
            ``auto_incoming`` off, only answers ``advise``.
        :param medals: Medals you have.
        :return: ``place`` with your offer, ``wait`` or ``decline``.
        :raises ValueError: If ``medals`` is negative.

        **Usage**

        .. code-block:: python

            from wttd import PriceBook, TradeBot, WttdClient

            with WttdClient() as wttd:
                bot = TradeBot(PriceBook(wttd))
                print(bot.open("SomePlayer", {"Money": 3}).command)
        """
        check_offer((), medals)
        with self._lock:
            now = self._clock()
            if current := self._trade:
                if current.player == player and now - current.seen <= _STALE_TIMEOUT:
                    return Step(command=Command.WAIT, reason=Reason.BUSY)
                self._end(current, "replaced")
            owned = dict(inventory)
            trade = _Trade(
                id=uuid.uuid4().hex[:8],
                player=player,
                inventory=owned,
                rules=self._rules(owned),
                since=now,
                seen=now,
                medals=medals,
                incoming=target is None,
                advise=target is None and not self._settings.auto_incoming,
                requested=None if target is None else fold(target),
            )
            self._trade = trade
            if target is None:
                return self._step(Command.WAIT, Reason.WAITING_FOR_ITEM)
            return self._guard(trade, lambda: self._ask(trade, target))

    def update(self, window: TradeWindow) -> Step:
        """
        Report what the trade window shows and get the next step.

        :param window: The current content of both sides.
        :return: What to do now.

        **Usage**

        .. code-block:: python

            from wttd import PriceBook, TradeBot, TradeWindow, WttdClient

            with WttdClient() as wttd:
                bot = TradeBot(PriceBook(wttd))
                bot.open("SomePlayer", {"Money": 3})
                print(bot.update(TradeWindow(receive={"BTR-80": 1})).reason)
        """
        with self._lock:
            trade = self._trade
            if trade is None:
                return Step(command=Command.IDLE, reason=Reason.NO_TRADE)
            now = trade.seen = self._clock()
            if window != trade.window:
                self._observe(trade, window, now)
            return self._guard(trade, lambda: self._advance(trade, now))

    def review(self, revision: int, accept: bool) -> Step:
        """
        Pass on your decision about a ``review``.

        :param revision: Revision of the step that asked.
        :param accept: Whether to take the trade.
        :return: ``ready``, ``decline``, or ``wait`` if the trade has changed.

        **Usage**

        .. code-block:: python

            from wttd import PriceBook, TradeBot, WttdClient

            with WttdClient() as wttd:
                bot = TradeBot(PriceBook(wttd))
                print(bot.review(revision=1, accept=False).reason)
        """
        with self._lock:
            trade = self._trade
            if trade is None:
                return Step(command=Command.IDLE, reason=Reason.NO_TRADE)
            now = trade.seen = self._clock()
            if trade.asked != revision or trade.revision != revision:
                return self._step(Command.WAIT, Reason.OUTDATED)
            trade.asked = None
            self._record(trade, "review", "accepted" if accept else "declined")
            if not accept:
                return self._decline(trade, Reason.USER_DECLINED)
            if not self._matches(trade, trade.window):
                self._record(trade, "end", "manual")
                self._trade = None
                return Step(command=Command.IDLE, reason=Reason.NO_TRADE)
            trade.approved = trade.reviewed = revision
            trade.since = now
            if self._settings.test_mode:
                return self._step(Command.WAIT, Reason.TEST_MODE)
            return self._step(Command.READY, Reason.OK)

    def confirm(self, revision: int, window: TradeWindow) -> bool:
        """
        Check the window and the prices once more, right before pressing ready.

        Call it before ready and again before any final confirmation.

        :param revision: Revision of the ``ready`` step.
        :param window: What the window shows now.
        :return: ``True`` only if nothing has changed since the approval and the
            trade still passes at current prices.

        **Usage**

        .. code-block:: python

            from wttd import PriceBook, TradeBot, TradeWindow, WttdClient

            with WttdClient() as wttd:
                bot = TradeBot(PriceBook(wttd))
                print(bot.confirm(1, TradeWindow()))  # False: nothing approved
        """
        with self._lock:
            trade = self._trade
            if trade is None:
                return False
            now = trade.seen = self._clock()
            if window != trade.window:
                self._observe(trade, window, now)
                return False
            if self._settings.test_mode:
                return False
            if not trade.approved == trade.revision == revision:
                return False
            if trade.reviewed == revision:
                return True
            try:
                decision = self._evaluate(trade, window)
            except WttdError:
                return False
            trade.decision = decision
            if decision.action is not Action.ACCEPT:
                trade.approved = None
                self._record(trade, "recheck")
                return False
            return True

    def finish(self, inventory: Mapping[str, int]) -> dict[str, Wish]:
        """
        Record a completed trade, with your inventory as it is now.

        Wishlist items you now have enough of are dropped from the wishlist and
        stay protected for the rest of the session.

        :param inventory: Everything you own after the trade.
        :return: What is still wanted.

        **Usage**

        .. code-block:: python

            from wttd import PriceBook, TradeBot, WttdClient

            with WttdClient() as wttd:
                bot = TradeBot(PriceBook(wttd))
                print(bot.finish({"Money": 3}))
        """
        with self._lock:
            if trade := self._trade:
                self._record(trade, "end", "completed")
                self._cooled.pop(trade.player, None)
                self._forget_refusals(trade.player)
                numbers = trade.decision.trade if trade.decision else None
                if trade.approved == trade.revision and numbers:
                    self._session_loss += max(0, -numbers.profit)
                self._trade = None
            owned = {fold(name): count for name, count in inventory.items()}
            for name, wish in list(self._wishlist.items()):
                if owned.get(fold(name), 0) >= wish.quantity:
                    del self._wishlist[name]
                    self._acquired[name] = wish.quantity
            return dict(self._wishlist)

    def close(self) -> None:
        """
        Forget the trade: the player left or closed it.

        **Usage**

        .. code-block:: python

            from wttd import PriceBook, TradeBot, WttdClient

            with WttdClient() as wttd:
                TradeBot(PriceBook(wttd)).close()
        """
        with self._lock:
            if self._trade:
                self._end(self._trade, "closed")

    @property
    def trade_id(self) -> str | None:
        """Identifier of the open trade."""
        trade = self._trade
        return trade.id if trade else None

    def _judge(self, age: float = PRICE_AGE) -> Judge:
        return Judge(
            lambda name: self._prices.find(name, age),
            self._prices.history,
            lambda item: self._prices.is_stale(item, age),
        )

    def _budget(self) -> float | None:
        most = self._settings.max_session_loss
        return None if most is None else max(0.0, most - self._session_loss)

    def _refusal(self, player: str, item: str, now: float) -> _Refusal | None:
        refusal = self._refusals.get((player, fold(item)))
        if refusal is None or now - refusal.at > _REFUSAL_MEMORY:
            return None
        return refusal

    def _forget_refusals(self, player: str) -> None:
        self._refusals = {
            key: refusal for key, refusal in self._refusals.items() if key[0] != player
        }

    def _rules(self, inventory: Mapping[str, int]) -> TradeRules:
        rules = self._settings.rules
        owned = {fold(name): count for name, count in inventory.items()}
        reserve = dict(rules.reserve)
        missing = {}
        for name, wish in self._wishlist.items():
            reserve[name] = max(reserve.get(name, 0), wish.quantity)
            count = wish.quantity - owned.get(fold(name), 0)
            if count > 0:
                missing[name] = replace(wish, quantity=count)
        for name, quantity in self._acquired.items():
            reserve[name] = max(reserve.get(name, 0), quantity)
        return replace(rules, wishlist=missing, reserve=reserve)

    def _ask(self, trade: _Trade, target: str) -> Step:
        trade.targets = self._pays(trade.rules, {target: 1})
        if not trade.targets:
            return self._decline(trade, Reason.WRONG_ITEM)
        return self._build(trade, _basis_of("items", trade.targets))

    def _pays(self, rules: TradeRules, items: Mapping[str, int]) -> _Wanted:
        wishes = {fold(name): wish for name, wish in rules.wishes.items()}
        paid = {}
        for name, count in items.items():
            key = fold(name)
            if count <= 0:
                continue
            if key in wishes:
                if not self._settings.pay_for_extra_copies:
                    count = min(count, wishes[key].quantity)
                paid[key] = (name, count)
            elif self._settings.just_profit and not self._is_filler(name, rules):
                paid[key] = (name, count)
        return paid

    def _is_filler(self, name: str, rules: TradeRules) -> bool:
        try:
            item = self._prices.find(name, PRICE_AGE)
        except ItemNotFoundError:
            return False
        return is_junk(item, rules) or is_random_skin(item, rules)

    def _rules_for(self, trade: _Trade, paid: _Wanted) -> TradeRules:
        rules = trade.rules
        if paid.keys() & {fold(name) for name in rules.wishlist}:
            return rules
        least = max(rules.min_profit_percent, self._settings.just_profit_percent)
        return replace(rules, min_profit_percent=least)

    def _least_percent(self, trade: _Trade) -> float:
        rules = trade.rules
        if trade.incoming:
            return min(rules.min_offer_percent, rules.gift_below_percent)
        return rules.min_offer_percent

    def _target(
        self,
        players: Mapping[str, Mapping[str, int]],
        inventory: dict[str, int],
        medals: int,
        now: float,
    ) -> tuple[str, str] | None:
        rules = self._rules(inventory)
        wishes = {fold(name): wish for name, wish in rules.wishes.items()}
        kept = {fold(name) for name in rules.keep}
        wished: list[tuple[float, float, float, str, str]] = []
        others: list[tuple[float, float, float, str, str]] = []
        for player, items in players.items():
            last = self._cooled.get(player, float("-inf"))
            if now - last < self._settings.player_cooldown:
                continue
            for name, count in items.items():
                key = fold(name)
                wish = wishes.get(key)
                extra = self._settings.just_profit and key not in kept
                if count <= 0 or not (wish or extra):
                    continue
                refusal = self._refusal(player, name, now)
                if refusal and refusal.count >= self._settings.max_refusals:
                    continue
                try:
                    item = self._prices.find(name, PRICE_AGE)
                except ItemNotFoundError:
                    continue
                if item.value is None:
                    continue
                if wish:
                    entry = (-wish.priority, -item.value, last, player, item.name)
                    wished.append(entry)
                elif not (is_junk(item, rules) or is_random_skin(item, rules)):
                    others.append((-item.demand, -item.value, last, player, item.name))
        least = max(rules.min_profit_percent, self._settings.just_profit_percent)
        profit = replace(rules, min_profit_percent=least)
        for found, judged, most in (
            (wished, rules, len(wished)),
            (others, profit, _PROFIT_CANDIDATES),
        ):
            affordable: dict[str, bool] = {}
            for *_, player, name in sorted(found):
                if name not in affordable:
                    if len(affordable) == most:
                        break
                    plan = self._judge().suggest(
                        inventory,
                        {name: 1},
                        rules=judged,
                        medals=medals,
                        loss_budget=self._budget(),
                    )
                    affordable[name] = plan.action is Action.OFFER
                if affordable[name]:
                    return player, name
        return None

    def _matches(self, trade: _Trade, window: TradeWindow | None) -> bool:
        if trade.offer is None or window is None:
            return False
        if window.give_medals != trade.offer_medals:
            return False
        shown = {fold(name): count for name, count in window.give.items()}
        return shown == {fold(name): count for name, count in trade.offer.items()}

    def _observe(self, trade: _Trade, window: TradeWindow, now: float) -> None:
        placing = (
            trade.offer is not None
            and not trade.placed
            and trade.window is not None
            and window.give != trade.window.give
        )
        if trade.approved is not None or trade.asked is not None or placing:
            trade.since = now
        trade.window = window
        trade.revision += 1
        trade.changed_at = now
        trade.approved = trade.asked = None
        if not trade.placed and self._matches(trade, window):
            trade.placed, trade.since = True, now

    def _advance(self, trade: _Trade, now: float) -> Step:
        settings = self._settings
        window = trade.window
        assert window is not None
        if trade.advise:
            return self._advise(trade, window, now)
        if trade.approved == trade.revision:
            if now - trade.since > settings.ready_timeout:
                return self._decline(trade, Reason.TIMEOUT)
            reason = Reason.TEST_MODE if settings.test_mode else Reason.AWAITING_PARTNER
            return self._step(Command.WAIT, reason)
        if trade.asked == trade.revision:
            if now - trade.since > _REVIEW_TIMEOUT:
                return self._decline(trade, Reason.REVIEW_TIMEOUT)
            return self._step(Command.WAIT, Reason.AWAITING_USER)
        expired = now - trade.since > settings.item_timeout
        if now - trade.changed_at < settings.settle_time:
            if expired:
                return self._decline(trade, Reason.TIMEOUT)
            return self._step(Command.WAIT, Reason.SETTLING)

        theirs = bool(window.receive or window.receive_medals)
        if trade.offer is not None:
            if not self._matches(trade, window):
                if expired:
                    return self._decline(trade, Reason.PLACEMENT_FAILED)
                return self._step(Command.PLACE, Reason.OFFER)
            if not trade.placed:
                trade.placed, trade.since, expired = True, now, False
            if theirs and self._pays_already(trade, window):
                return self._verdict(trade, window, now)

        basis = self._basis(trade, window)
        unanswered = trade.unanswered == trade.revision
        if basis and not unanswered and (basis != trade.basis or trade.offer is None):
            return self._build(trade, basis)
        if unanswered or trade.offer is None or not theirs or not basis:
            if expired:
                return self._decline(trade, Reason.TIMEOUT)
            return self._step(Command.WAIT, Reason.WAITING_FOR_ITEM)
        return self._verdict(trade, window, now)

    def _basis(self, trade: _Trade, window: TradeWindow) -> _Basis | None:
        theirs = window.receive or window.receive_medals
        if trade.incoming and theirs and self._gift(trade, window):
            return "gift", ()
        if paid := self._pays(trade.rules, window.receive):
            return _basis_of("items", paid)
        if trade.incoming:
            sells = trade.rules.sell or self._settings.just_profit
            if sells and not window.receive and window.receive_medals:
                return "sell", (("medals", window.receive_medals),)
            return None
        if trade.offer is None and trade.targets:
            return _basis_of("items", trade.targets)
        return None

    def _gift(self, trade: _Trade, window: TradeWindow) -> Decision | None:
        return self._judge().gift(
            trade.inventory,
            window.receive,
            receive_medals=window.receive_medals,
            rules=trade.rules,
        )

    def _evaluate(self, trade: _Trade, window: TradeWindow) -> Decision:
        return self._judge(_READY_PRICE_AGE).decide(
            window.give,
            window.receive,
            give_medals=window.give_medals,
            receive_medals=window.receive_medals,
            rules=self._rules_for(trade, self._pays(trade.rules, window.receive)),
            inventory=trade.inventory,
            loss_budget=self._budget(),
        )

    def _pays_already(self, trade: _Trade, window: TradeWindow) -> bool:
        if self._owes(trade, window):
            return False
        decision = self._evaluate(trade, window)
        percent = decision.trade.profit_percent if decision.trade else None
        if decision.action is not Action.ACCEPT or percent is None:
            return False
        return percent >= HUGE_WIN_PERCENT or self._only_bonus(trade, window)

    def _only_bonus(self, trade: _Trade, window: TradeWindow) -> bool:
        if trade.requested is None or not trade.targets:
            return False
        wishes = {fold(name) for name in trade.rules.wishlist}
        paid = {n: c for n, (_, c) in self._pays(trade.rules, window.receive).items()}
        asked = {name: count for name, (_, count) in trade.targets.items()}
        if any(paid.get(name, 0) < count for name, count in asked.items()):
            return False
        return all(paid[n] == asked.get(n) for n in paid.keys() & wishes)

    def _owes(self, trade: _Trade, window: TradeWindow) -> bool:
        if not self._settings.pay_for_extra_copies:
            return False
        return any(
            count > trade.targets[key][1]
            for key, (_, count) in self._pays(trade.rules, window.receive).items()
            if key in trade.targets
        )

    def _advise(self, trade: _Trade, window: TradeWindow, now: float) -> Step:
        if now - trade.changed_at < self._settings.settle_time:
            return self._step(Command.WAIT, Reason.SETTLING)
        if not window.receive and not window.receive_medals:
            return self._step(Command.WAIT, Reason.WAITING_FOR_ITEM)
        if trade.advised != trade.revision:
            self._judge_incoming(trade, window)
            trade.advised = trade.revision
            self._record(trade, "advice")
        return self._step(Command.ADVISE, trade.advice)

    def _judge_incoming(self, trade: _Trade, window: TradeWindow) -> None:
        judge = self._judge()
        options: list[Decision] = []
        refusal = None
        if gift := self._gift(trade, window):
            if gift.action is Action.OFFER:
                options.append(gift)
            else:
                refusal = gift
        while not gift and not refusal and len(options) < _OPTIONS:
            plan = judge.suggest(
                trade.inventory,
                window.receive,
                receive_medals=window.receive_medals,
                rules=trade.rules,
                tried=[option.give for option in options],
                medals=trade.medals,
                least_percent=self._least_percent(trade),
                loss_budget=self._budget(),
            )
            if plan.action is Action.OFFER:
                options.append(plan)
            else:
                refusal = plan
        verdict = None
        if window.give or window.give_medals:
            verdict = judge.decide(
                window.give,
                window.receive,
                give_medals=window.give_medals,
                receive_medals=window.receive_medals,
                rules=trade.rules,
                inventory=trade.inventory,
                loss_budget=self._budget(),
            )
        trade.options = tuple(options)
        trade.decision = verdict or (None if options else refusal)
        trade.advice = refusal.reason if refusal and not options else Reason.OK

    def _verdict(self, trade: _Trade, window: TradeWindow, now: float) -> Step:
        decision = self._evaluate(trade, window)
        trade.decision = decision
        self._record(trade, "verdict")
        if decision.action is Action.ACCEPT:
            trade.approved, trade.since = trade.revision, now
            if self._settings.test_mode:
                return self._step(Command.WAIT, Reason.TEST_MODE)
            return self._step(Command.READY, Reason.OK)
        if decision.action is Action.REVIEW:
            trade.asked, trade.since = trade.revision, now
            return self._step(Command.ASK_USER, decision.reason)
        priced = decision.reason in _PRICE_REASONS
        if priced and (basis := self._basis(trade, window)):
            return self._build(trade, basis)
        return self._decline(trade, decision.reason)

    def _for_sale(self, trade: _Trade) -> dict[str, int]:
        if sell := {fold(name) for name in trade.rules.sell}:
            return {n: c for n, c in trade.inventory.items() if fold(n) in sell}
        return {name: count - 1 for name, count in trade.inventory.items() if count > 1}

    def _build(self, trade: _Trade, basis: _Basis) -> Step:
        if trade.offers_made >= _MAX_OFFERS:
            return self._decline(trade, Reason.TOO_MANY_CHANGES)
        window = trade.window or TradeWindow()
        kind = basis[0]
        tried = trade.offers if basis == trade.basis else []
        paid: _Wanted = {}
        if kind == "gift":
            gift = self._gift(trade, window)
            decision = gift or Decision(action=Action.DECLINE, reason=Reason.NO_OFFER)
        else:
            inventory = self._for_sale(trade)
            if kind == "items":
                paid = self._pays(trade.rules, window.receive) or trade.targets
                inventory = trade.inventory
            decision = self._judge().suggest(
                inventory,
                dict(paid.values()),
                receive_medals=window.receive_medals,
                rules=self._rules_for(trade, paid),
                tried=tried,
                medals=trade.medals if kind == "items" else 0,
                least_percent=self._least_percent(trade),
                refused_value=self._refused_value(trade, paid),
                loss_budget=self._budget(),
            )
        if decision.action is Action.DECLINE and self._may_complete(
            trade, window, kind, paid, decision.reason
        ):
            trade.unanswered = trade.revision
            return self._step(Command.WAIT, Reason.WAITING_FOR_ITEM)
        trade.targets = paid
        trade.decision = decision
        now = self._clock()
        if decision.action is Action.REVIEW:
            trade.basis, trade.offer, trade.offers = basis, None, tried
            trade.asked, trade.since = trade.revision, now
            self._record(trade, "verdict")
            return self._step(Command.ASK_USER, decision.reason)
        if decision.action is not Action.OFFER:
            return self._decline(trade, decision.reason)
        trade.basis = basis
        trade.offer = dict(decision.give)
        trade.offer_medals = decision.give_medals
        trade.offer_value = decision.trade.given if decision.trade else 0.0
        trade.offers = [*tried, trade.offer]
        trade.offers_made += 1
        trade.placed = False
        trade.since = now
        self._record(trade, "offer")
        return self._step(Command.PLACE, Reason.OFFER)

    def _refused_value(self, trade: _Trade, paid: _Wanted) -> float | None:
        if trade.requested is None or paid.keys() != {trade.requested}:
            return None
        refusal = self._refusal(trade.player, trade.requested, self._clock())
        return refusal.value if refusal else None

    def _may_complete(
        self,
        trade: _Trade,
        window: TradeWindow,
        kind: str,
        paid: _Wanted,
        reason: Reason,
    ) -> bool:
        if reason not in _INCOMPLETE_REASONS:
            return False
        if kind == "sell":
            return True
        received = {fold(name) for name in window.receive}
        if not received:
            return False
        if trade.requested is not None and trade.requested not in received:
            return True
        wished = {fold(name) for name in trade.rules.wishlist}
        return kind == "items" and not paid.keys() & wished

    def _guard(self, trade: _Trade, action: Callable[[], Step]) -> Step:
        try:
            step = action()
        except WttdError:
            trade.failures += 1
            if trade.failures > _PRICE_RETRIES and not trade.advise:
                return self._decline(trade, Reason.PRICES_UNAVAILABLE)
            return self._step(Command.WAIT, Reason.PRICES_UNAVAILABLE)
        trade.failures = 0
        return step

    def _step(self, command: Command, reason: Reason) -> Step:
        trade = self._trade
        assert trade is not None
        place = command is Command.PLACE and trade.offer is not None
        return Step(
            command=command,
            reason=reason,
            trade_id=trade.id,
            revision=trade.revision,
            player=trade.player,
            targets=tuple(name for name, _ in trade.targets.values()),
            give=dict(trade.offer or {}) if place else {},
            give_medals=trade.offer_medals if place else 0,
            decision=trade.decision,
            options=trade.options if command is Command.ADVISE else (),
        )

    def _decline(self, trade: _Trade, reason: Reason) -> Step:
        step = self._step(Command.DECLINE, reason)
        self._end(trade, "declined", reason)
        return step

    def _end(self, trade: _Trade, result: str, reason: Reason | None = None) -> None:
        self._record(trade, "end", result, reason)
        now = self._clock()
        self._cooled[trade.player] = now
        item = trade.requested
        walked_away = result == "closed" or reason is Reason.TIMEOUT
        if walked_away and trade.placed and item is not None and item in trade.targets:
            before = self._refusal(trade.player, item, now)
            count = before.count + 1 if before else 1
            refusal = _Refusal(count, trade.offer_value, now)
            self._refusals[trade.player, item] = refusal
        self._trade = None

    def _drop_stale(self, now: float) -> None:
        trade = self._trade
        if trade and now - trade.seen > _STALE_TIMEOUT:
            self._end(trade, "stale")

    def _record(
        self,
        trade: _Trade,
        event: str,
        result: str | None = None,
        reason: Reason | None = None,
    ) -> None:
        window = trade.window
        decision = trade.decision
        numbers = decision.trade if decision else None
        self._log(
            {
                "time": _now(),
                "event": event,
                "trade": trade.id,
                "player": trade.player,
                "attempt": len(trade.offers),
                "revision": trade.revision,
                "targets": [name for name, _ in trade.targets.values()],
                "offer": trade.offer,
                "offer_medals": trade.offer_medals,
                "give": dict(window.give) if window else {},
                "receive": dict(window.receive) if window else {},
                "given": numbers.given if numbers else None,
                "received": numbers.received if numbers else None,
                "verdict": decision.action if decision else None,
                "reason": reason or (decision.reason if decision else None),
                "result": result,
            }
        )


def _basis_of(kind: str, paid: _Wanted) -> _Basis:
    return kind, tuple(sorted((key, count) for key, (_, count) in paid.items()))


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
