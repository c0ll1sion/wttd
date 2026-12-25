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
from ..utils import fold
from .judge import Judge
from .price_book import PriceBook

# A trade that needs more offers than this is being played with.
_MAX_OFFERS = 10
# How many ways to pay are shown for a trade you were asked into.
_OPTIONS = 3
# Refusals that a cheaper offer from the same inventory may solve.
_PRICE_REASONS = {
    Reason.LOW_PROFIT,
    Reason.DEMAND_DROP,
    Reason.SPLIT,
    Reason.LOSS_LIMIT,
    Reason.SKIN_PADDING,
}

_Wanted = dict[str, tuple[str, int]]

_logger = logging.getLogger("wttd.trade")


def _log_record(record: dict[str, Any]) -> None:
    _logger.info(json.dumps(record))


@dataclass
class _Trade:
    id: str
    player: str
    inventory: dict[str, int]
    rules: TradeRules
    since: float
    targets: _Wanted = field(default_factory=dict)
    offer: dict[str, int] | None = None
    offers: list[dict[str, int]] = field(default_factory=list)
    offers_made: int = 0
    window: TradeWindow | None = None
    revision: int = 0
    changed_at: float = float("-inf")
    placed: bool = False
    removed: dict[str, str] = field(default_factory=dict)
    approved: int | None = None
    asked: int | None = None
    failures: int = 0
    decision: Decision | None = None
    # The other player asked for this trade, so the bot only advises.
    incoming: bool = False
    options: tuple[Decision, ...] = ()
    advice: Reason = Reason.OK
    advised: int | None = None


class TradeBot:
    """
    Runs one trade at a time for a trading script, without touching the game.

    The script reports what it sees and does what the returned
    :class:`~wttd.Step` says. Call :meth:`update` on every change of the trade
    window and also about twice a second, which is how timeouts happen. The bot
    remembers refusals, the session's loss and what you still want.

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
                print("Put in:", step.give)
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
        self._refusals: dict[tuple[str, str], int] = {}
        self._asked_at: dict[str, float] = {}
        self._requested_at = float("-inf")
        self._acquired: set[str] = set()
        self.session_loss = 0
        """Medals lost in completed trades."""
        self.configure(settings or BotSettings())

    @property
    def wishlist(self) -> dict[str, Wish]:
        """What is still wanted."""
        return dict(self._wishlist)

    def configure(self, settings: BotSettings) -> None:
        """
        Change the settings, keeping refusals and the session's loss.

        An open trade finishes under the settings it started with.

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
            self._wishlist = dict(settings.rules.wishlist)

    def choose(
        self,
        players: Mapping[str, Mapping[str, int]],
        inventory: Mapping[str, int],
    ) -> Step:
        """
        Pick whom to send a trade request, and for which item.

        The wishlist item with the highest priority comes first, then the most
        valuable one, as long as your inventory can pay for it.

        :param players: What each player on the server owns.
        :param inventory: Everything you own.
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
            if self._trade:
                return Step(command=Command.IDLE, reason=Reason.BUSY)
            now = self._clock()
            if now - self._requested_at < self._settings.request_cooldown:
                return Step(command=Command.IDLE, reason=Reason.COOLDOWN)
            try:
                found = self._target(players, dict(inventory))
            except WttdError:
                return Step(command=Command.IDLE, reason=Reason.PRICES_UNAVAILABLE)
            if not found:
                return Step(command=Command.IDLE, reason=Reason.NOTHING_WANTED)
            player, name = found
            self._requested_at = self._asked_at[player] = now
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
    ) -> Step:
        """
        Start a trade when its window opens.

        :param player: Name of the other player.
        :param inventory: Everything you own.
        :param target: The item asked for, if you sent the request. Without it
            the other player asked you: the bot then never places, presses ready
            or declines, and only answers ``advise`` once they put something in.
        :return: ``place`` with your offer, ``wait`` or ``decline``.

        **Usage**

        .. code-block:: python

            from wttd import PriceBook, TradeBot, WttdClient

            with WttdClient() as wttd:
                bot = TradeBot(PriceBook(wttd))
                print(bot.open("SomePlayer", {"Money": 3}).command)
        """
        with self._lock:
            if self._trade:
                return Step(command=Command.WAIT, reason=Reason.BUSY)
            owned = dict(inventory)
            trade = _Trade(
                id=uuid.uuid4().hex[:8],
                player=player,
                inventory=owned,
                rules=self._rules(owned),
                since=self._clock(),
            )
            self._trade = trade
            if target is None:
                trade.incoming = True
                return self._step(Command.WAIT, Reason.WAITING_FOR_ITEM)
            trade.targets = self._wanted(trade.rules, {target: 1})
            if not trade.targets:
                return self._decline(trade, Reason.WRONG_ITEM)
            if self._blocked(player, fold(target)):
                return self._decline(trade, Reason.REFUSED)
            return self._guard(trade, lambda: self._offer(trade, Reason.NO_OFFER))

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
            now = self._clock()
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
            if trade.asked != revision or trade.revision != revision:
                return self._step(Command.WAIT, Reason.OUTDATED)
            trade.asked = None
            self._record(trade, "review", "accepted" if accept else "declined")
            if not accept:
                return self._decline(trade, Reason.USER_DECLINED)
            if not self._matches(trade, trade.window):
                # Nothing of ours is in the window: the trade is now yours.
                self._record(trade, "end", "manual")
                self._trade = None
                return Step(command=Command.IDLE, reason=Reason.NO_TRADE)
            trade.approved = revision
            trade.since = self._clock()
            if self._settings.test_mode:
                return self._step(Command.WAIT, Reason.TEST_MODE)
            return self._step(Command.READY, Reason.OK)

    def confirm(self, revision: int, window: TradeWindow) -> bool:
        """
        Check the window once more, right before pressing ready.

        Call it before ready and again before any final confirmation.

        :param revision: Revision of the ``ready`` step.
        :param window: What the window shows now.
        :return: ``True`` only if nothing has changed since the approval.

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
            if window != trade.window:
                self._observe(trade, window, self._clock())
                return False
            if self._settings.test_mode:
                return False
            return trade.approved == trade.revision == revision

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
            trade = self._trade
            if trade:
                if trade.decision and trade.decision.trade:
                    self.session_loss += max(0, -trade.decision.trade.profit)
                self._record(trade, "end", "completed")
                self._trade = None
            owned = {fold(name): count for name, count in inventory.items()}
            for name, wish in list(self._wishlist.items()):
                if owned.get(fold(name), 0) >= wish.quantity:
                    del self._wishlist[name]
                    self._acquired.add(name)
            return dict(self._wishlist)

    def close(self) -> None:
        """
        Forget the trade: the player left or closed it. This is not a refusal.

        **Usage**

        .. code-block:: python

            from wttd import PriceBook, TradeBot, WttdClient

            with WttdClient() as wttd:
                TradeBot(PriceBook(wttd)).close()
        """
        with self._lock:
            if self._trade:
                self._record(self._trade, "end", "closed")
                self._trade = None

    @property
    def trade_id(self) -> str | None:
        """Identifier of the open trade."""
        trade = self._trade
        return trade.id if trade else None

    def _judge(self) -> Judge:
        age = self._settings.max_price_age
        return Judge(
            lambda name: self._prices.find(name, age),
            self._prices.history,
            lambda item: self._prices.is_stale(item, age),
        )

    def _budget(self) -> float | None:
        most = self._settings.max_session_loss
        return None if most is None else max(0.0, most - self.session_loss)

    def _rules(self, inventory: Mapping[str, int]) -> TradeRules:
        # The wishlist becomes what is still missing; the rest stays protected.
        rules = self._settings.rules
        owned = {fold(name): count for name, count in inventory.items()}
        missing = {}
        enough = set(self._acquired)
        for name, wish in self._wishlist.items():
            count = wish.quantity - owned.get(fold(name), 0)
            if count > 0:
                missing[name] = replace(wish, quantity=count)
            else:
                enough.add(name)
        return replace(rules, wishlist=missing, keep={*rules.keep, *enough})

    def _wanted(self, rules: TradeRules, items: Mapping[str, int]) -> _Wanted:
        wishes = {fold(name) for name in rules.wishlist}
        return {
            fold(name): (name, count)
            for name, count in items.items()
            if fold(name) in wishes and count > 0
        }

    def _blocked(self, player: str, item: str) -> bool:
        return self._refusals.get((player, item), 0) >= self._settings.max_refusals

    def _target(
        self,
        players: Mapping[str, Mapping[str, int]],
        inventory: dict[str, int],
    ) -> tuple[str, str] | None:
        settings = self._settings
        rules = self._rules(inventory)
        priorities = {fold(n): wish.priority for n, wish in rules.wishlist.items()}
        found = []
        for player, items in players.items():
            for key, (name, _) in self._wanted(rules, items).items():
                if self._blocked(player, key):
                    continue
                try:
                    item = self._prices.find(name, settings.max_price_age)
                except ItemNotFoundError:
                    continue
                if item.value is None:
                    continue
                last = self._asked_at.get(player, float("-inf"))
                found.append((-priorities[key], -item.value, last, player, item.name))
        judge = self._judge()
        affordable: dict[str, bool] = {}
        for *_, player, name in sorted(found):
            if name not in affordable:
                plan = judge.suggest(
                    inventory,
                    {name: 1},
                    rules=rules,
                    loss_budget=self._budget(),
                )
                affordable[name] = plan.action is Action.OFFER
            if affordable[name]:
                return player, name
        return None

    def _matches(self, trade: _Trade, window: TradeWindow | None) -> bool:
        if trade.offer is None or window is None or window.give_medals:
            return False
        shown = {fold(name): count for name, count in window.give.items()}
        return shown == {fold(name): count for name, count in trade.offer.items()}

    def _observe(self, trade: _Trade, window: TradeWindow, now: float) -> None:
        # A wishlist item taken out after our offer was in place is a refusal,
        # even if it comes back a moment later. Our own changes are not.
        if trade.placed and trade.window is not None:
            before = self._wanted(trade.rules, trade.window.receive)
            after = self._wanted(trade.rules, window.receive)
            most = {fold(n): w.quantity for n, w in trade.rules.wishlist.items()}
            for key, (name, count) in before.items():
                # Taking back an extra copy is not a refusal of the item.
                if after.get(key, ("", 0))[1] < min(count, most[key]):
                    trade.removed[key] = name
        # A change that cancels an approval gets a fresh wait of its own.
        if trade.approved is not None or trade.asked is not None:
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
        if trade.incoming:
            return self._advise(trade, window, now)
        if trade.approved == trade.revision:
            if now - trade.since > settings.item_timeout:
                return self._decline(trade, Reason.TIMEOUT)
            reason = Reason.TEST_MODE if settings.test_mode else Reason.AWAITING_PARTNER
            return self._step(Command.WAIT, reason)
        if trade.asked == trade.revision:
            if now - trade.since > settings.review_timeout:
                return self._decline(trade, Reason.REVIEW_TIMEOUT)
            return self._step(Command.WAIT, Reason.AWAITING_USER)
        expired = now - trade.since > settings.item_timeout
        if now - trade.changed_at < settings.settle_time:
            if expired:
                return self._decline(trade, Reason.TIMEOUT)
            return self._step(Command.WAIT, Reason.SETTLING)

        wanted = self._wanted(trade.rules, window.receive)
        if wanted.keys() - trade.targets.keys():
            # A wishlist item that was not part of the trade: start over for it.
            trade.removed.clear()
            return self._retarget(trade, wanted)
        if trade.removed:
            return self._refused(trade, wanted)
        if wanted and _counts(wanted) != _counts(trade.targets):
            return self._retarget(trade, wanted)

        if trade.offer is None:
            return self._offer(trade, Reason.NO_OFFER)
        if not self._matches(trade, window):
            if expired:
                return self._decline(trade, Reason.PLACEMENT_FAILED)
            return self._step(Command.PLACE, Reason.OFFER)
        if not trade.placed:
            trade.placed, trade.since, expired = True, now, False
        if not window.receive and not window.receive_medals:
            if expired:
                return self._decline(trade, Reason.TIMEOUT)
            return self._step(Command.WAIT, Reason.WAITING_FOR_ITEM)
        if not wanted:
            return self._decline(trade, Reason.WRONG_ITEM)
        return self._verdict(trade, window, now)

    def _advise(self, trade: _Trade, window: TradeWindow, now: float) -> Step:
        # Say what could be given, and leave every move to the user.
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
        # Nothing was asked for, so everything they put in counts.
        rules = replace(trade.rules, count_unwanted_items=True)
        judge = self._judge()
        budget = self._budget()
        options: list[Decision] = []
        refusal = None
        while len(options) < _OPTIONS and refusal is None:
            plan = judge.suggest(
                trade.inventory,
                window.receive,
                receive_medals=window.receive_medals,
                rules=rules,
                tried=[option.give for option in options],
                escalate=False,
                loss_budget=budget,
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
                rules=rules,
                loss_budget=budget,
            )
        trade.options = tuple(options)
        trade.decision = verdict or (None if options else refusal)
        trade.advice = refusal.reason if refusal and not options else Reason.OK

    def _verdict(self, trade: _Trade, window: TradeWindow, now: float) -> Step:
        decision = self._judge().decide(
            window.give,
            window.receive,
            give_medals=window.give_medals,
            receive_medals=window.receive_medals,
            rules=trade.rules,
            loss_budget=self._budget(),
        )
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
        if decision.reason in _PRICE_REASONS:
            trade.offer = None
            return self._offer(trade, decision.reason, escalate=False)
        return self._decline(trade, decision.reason)

    def _retarget(self, trade: _Trade, wanted: _Wanted) -> Step:
        trade.targets = wanted
        trade.offers = []
        trade.offer = None
        return self._offer(trade, Reason.NO_OFFER)

    def _refused(self, trade: _Trade, wanted: _Wanted) -> Step:
        removed, trade.removed = trade.removed, {}
        for key in removed:
            pair = (trade.player, key)
            self._refusals[pair] = self._refusals.get(pair, 0) + 1
        self._record(trade, "refusal")
        if wanted:
            trade.targets = wanted
        if any(self._blocked(trade.player, key) for key in removed):
            return self._decline(trade, Reason.REFUSED)
        trade.offer = None
        return self._offer(trade, Reason.NO_MORE_OFFERS)

    def _offer(self, trade: _Trade, none_left: Reason, escalate: bool = True) -> Step:
        settings = self._settings
        if trade.offers_made >= _MAX_OFFERS:
            return self._decline(trade, Reason.TOO_MANY_CHANGES)
        if len(trade.offers) >= settings.max_refusals:
            return self._decline(trade, Reason.NO_MORE_OFFERS)
        decision = self._judge().suggest(
            trade.inventory,
            dict(trade.targets.values()),
            receive_medals=trade.window.receive_medals if trade.window else 0,
            rules=trade.rules,
            tried=trade.offers,
            escalate=escalate,
            loss_budget=self._budget(),
        )
        trade.decision = decision
        now = self._clock()
        if decision.action is Action.REVIEW:
            trade.asked, trade.since = trade.revision, now
            self._record(trade, "verdict")
            return self._step(Command.ASK_USER, decision.reason)
        if decision.action is not Action.OFFER:
            reason = decision.reason
            return self._decline(
                trade, none_left if reason is Reason.NO_OFFER else reason
            )
        trade.offer = dict(decision.give)
        trade.offers.append(trade.offer)
        trade.offers_made += 1
        trade.placed = False
        trade.since = now
        self._record(trade, "offer")
        return self._step(Command.PLACE, Reason.OFFER)

    def _guard(self, trade: _Trade, action: Callable[[], Step]) -> Step:
        # A website failure never accepts anything: retry, then give up.
        try:
            step = action()
        except WttdError:
            trade.failures += 1
            # A trade you were asked into is yours to decline.
            if trade.failures > self._settings.price_retries and not trade.incoming:
                return self._decline(trade, Reason.PRICES_UNAVAILABLE)
            return self._step(Command.WAIT, Reason.PRICES_UNAVAILABLE)
        trade.failures = 0
        return step

    def _step(self, command: Command, reason: Reason) -> Step:
        trade = self._trade
        assert trade is not None
        place = command is Command.PLACE and trade.offer
        return Step(
            command=command,
            reason=reason,
            trade_id=trade.id,
            revision=trade.revision,
            player=trade.player,
            targets=tuple(name for name, _ in trade.targets.values()),
            give=dict(trade.offer or {}) if place else {},
            decision=trade.decision,
            options=trade.options if command is Command.ADVISE else (),
        )

    def _decline(self, trade: _Trade, reason: Reason) -> Step:
        step = replace(self._step(Command.DECLINE, reason))
        self._record(trade, "end", "declined", reason)
        self._trade = None
        return step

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
                "give": dict(window.give) if window else {},
                "receive": dict(window.receive) if window else {},
                "given": numbers.given if numbers else None,
                "received": numbers.received if numbers else None,
                "verdict": decision.action if decision else None,
                "reason": reason or (decision.reason if decision else None),
                "result": result,
            }
        )


def _counts(wanted: _Wanted) -> dict[str, int]:
    return {key: count for key, (_, count) in wanted.items()}


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
