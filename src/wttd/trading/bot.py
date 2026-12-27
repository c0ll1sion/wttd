import contextlib
import json
import logging
import os
import threading
import time
import uuid
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any

from ..enums import Action, Command, Reason
from ..exceptions import ItemNotFoundError, WttdError
from ..types import (
    TRADE_SLOTS,
    BotSettings,
    Decision,
    Step,
    TradeResult,
    TradeRules,
    TradeView,
    TradeWindow,
    ViewItem,
    Wish,
)
from ..utils import (
    HUGE_WIN_PERCENT,
    appraise,
    check_offer,
    fold,
    is_item_id,
    is_junk,
    is_random_skin,
    is_vehicle,
    is_weapon,
)
from .judge import Judge
from .memory import Memory
from .price_book import PRICE_AGE, READY_PRICE_AGE, PriceBook

_PRICE_RETRIES = 2
_REVIEW_TIMEOUT = 60.0
_REQUEST_COOLDOWN = 10.0
_LOAD_TIME = 2.0
_FEW_NAMES = 8
_TRADE_TIMEOUT = 300.0
_STALE_TIMEOUT = 30.0
_MAX_OFFERS = 10
_PATIENCE = 20.0
_EXTRA_PRICE_SWING = 40.0
_OPTIONS = 3
_SIMILAR = 5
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
_Candidate = tuple[tuple[float, ...], str, str]
_Basis = tuple[str, tuple[tuple[str, int], ...]]

_logger = logging.getLogger("wttd.trade")


def _log_record(record: dict[str, Any]) -> None:
    _logger.info(json.dumps(record))


@dataclass(frozen=True)
class _Base:
    offer: dict[str, int]
    medals: int
    value: float
    basis: _Basis | None
    targets: _Wanted


@dataclass
class _Trade:
    id: str
    player: str
    inventory: dict[str, int]
    rules: TradeRules
    opened: float
    since: float
    seen: float
    medals: int = 0
    incoming: bool = False
    advise: bool = False
    requested: frozenset[str] = frozenset()
    prepared: bool = False
    targets: _Wanted = field(default_factory=dict)
    basis: _Basis | None = None
    offer: dict[str, int] | None = None
    offer_medals: int = 0
    offer_value: float = 0.0
    offers: list[dict[str, int]] = field(default_factory=list)
    offers_made: int = 0
    base: _Base | None = None
    extras: _Wanted = field(default_factory=dict)
    extras_tried: _Wanted = field(default_factory=dict)
    extra_offers: list[dict[str, int]] = field(default_factory=list)
    leaders: tuple[str, ...] | None = None
    window: TradeWindow | None = None
    revision: int = 0
    changed_at: float = float("-inf")
    placed: bool = False
    by_hand: bool = False
    plan: Decision | None = None
    judged: int | None = None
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
    remembers whom it asked lately, what was refused, what was lost and what you
    still want.

    :param prices: Price cache to judge with.
    :param settings: How to trade; the defaults of
        :class:`~wttd.BotSettings` if omitted.
    :param log: Called with a record of every offer, verdict and outcome.
        By default they go to the ``wttd.trade`` logger as JSON.
    :param clock: Source of seconds for the timeouts.
    :param memory: JSON file to keep cooldowns, refusals and losses in between
        runs. Without it a restart forgets them.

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
        memory: str | os.PathLike[str] | None = None,
    ) -> None:
        self._prices = prices
        self._log = log or _log_record
        self._clock = clock
        self._lock = threading.RLock()
        self._trade: _Trade | None = None
        self._memory = Memory(memory, clock)
        self._requested_at = float("-inf")
        self._acquired: dict[str, int] = {}
        self.configure(settings or BotSettings())

    @property
    def wishlist(self) -> dict[str, Wish]:
        """What is still wanted."""
        return dict(self._wishlist)

    @property
    def session_loss(self) -> float:
        """Medals lost in trades of the last 24 hours, without the profits."""
        return self._memory.lost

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
        Pick whom to send a trade request, and for which items.

        The wishlist item with the highest priority comes first, then the most
        valuable one, as long as your inventory can pay for it; other wishlist
        items of that player are asked for along with it. With nothing wished for
        in reach, ``collect_vehicles`` and ``collect_weapons`` look for the most
        valuable item you do not own yet, and ``just_profit`` for an item in
        demand that can be had with a profit. Players asked lately are left
        alone.

        :param players: What each player on the server owns.
        :param inventory: Everything you own.
        :param medals: Medals you have.
        :return: ``request`` with the player and the targets, or ``idle``. With
            the reason ``loading_prices``, call it again to go on.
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
            theirs = {name for items in players.values() for name in items}
            wishes = [name for name in self._wishlist if not is_item_id(name)]
            try:
                others = [*inventory, *(theirs if self._browses() else ())]
                if not self._prepare(wishes, others, idle=True):
                    return Step(command=Command.IDLE, reason=Reason.LOADING_PRICES)
                self._learn(theirs)
                owned = {who: self._named(items) for who, items in players.items()}
                found = self._target(owned, self._named(inventory), medals, now)
            except WttdError:
                return Step(command=Command.IDLE, reason=Reason.PRICES_UNAVAILABLE)
            if not found:
                return Step(command=Command.IDLE, reason=Reason.NOTHING_WANTED)
            player, targets = found
            self._requested_at = now
            self._memory.meet(player)
            self._log(
                {
                    "time": _now(),
                    "event": "request",
                    "player": player,
                    "targets": list(targets),
                }
            )
            return Step(
                command=Command.REQUEST,
                reason=Reason.TARGET,
                player=player,
                targets=targets,
            )

    def open(
        self,
        player: str,
        inventory: Mapping[str, int],
        target: str | Sequence[str] | None = None,
        *,
        medals: int = 0,
    ) -> Step:
        """
        Start a trade when its window opens.

        A window for another player, or one not reported for half a minute,
        replaces the trade that was open.

        :param player: Name of the other player.
        :param inventory: Everything you own.
        :param target: The item asked for, or several, if you sent the request:
            the ``targets`` of :meth:`choose`. Without it the other player asked
            you: the bot waits for their items and, with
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
            self._learn(inventory)
            owned = self._named(inventory)
            names = [target] if isinstance(target, str) else list(target or ())
            targets = {self._name(name): 1 for name in names}
            trade = _Trade(
                id=uuid.uuid4().hex[:8],
                player=player,
                inventory=owned,
                rules=self._rules(owned),
                opened=now,
                since=now,
                seen=now,
                medals=medals,
                incoming=not targets,
                advise=not targets and not self._settings.auto_incoming,
                requested=frozenset(fold(name) for name in targets),
                targets={fold(name): (name, 1) for name in targets},
            )
            self._trade = trade
            if not targets:
                return self._step(Command.WAIT, Reason.WAITING_FOR_ITEM)
            return self._guard(trade, lambda: self._ask(trade, targets))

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
            window = self._read(window)
            now = trade.seen = self._clock()
            if window != trade.window:
                if self._learn(window.receive):
                    trade.rules = self._rules(trade.inventory)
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
            if not trade.by_hand and not self._matches(trade, trade.window):
                self._record(trade, "end", "manual")
                self._trade = None
                return Step(command=Command.IDLE, reason=Reason.NO_TRADE)
            trade.approved = trade.reviewed = revision
            trade.since = now
            return self._approve()

    def another_offer(self, option: int | None = None) -> Step:
        """
        Replace your offer with a different one that is just as acceptable.

        The new offer may be worth more or less than the last one. Offers already
        made in this trade are not repeated, unless the other side changes. After
        you changed your side by hand, this gives it back to the bot.

        :param option: Which of the ``options`` of :meth:`offers` to take,
            counting from 0; the bot picks if omitted.
        :return: ``place`` with the new offer and its profit in ``decision``, or
            ``wait`` with the reason ``no_more_offers`` if there is none and the
            last one stays. ``outdated`` means that the window has changed since
            :meth:`offers`. With ``auto_incoming`` off, ``advise`` with other
            options.

        **Usage**

        .. code-block:: python

            from wttd import BotSettings, PriceBook, TradeBot, TradeRules
            from wttd import WttdClient

            settings = BotSettings(rules=TradeRules(wishlist={"BTR-80": 1}))
            with WttdClient() as wttd:
                bot = TradeBot(PriceBook(wttd), settings)
                bot.open("SomePlayer", {"Gold Rush": 2, "Ice Lake": 1}, "BTR-80")
                print(bot.another_offer().reason)
        """
        with self._lock:
            trade = self._trade
            if trade is None:
                return Step(command=Command.IDLE, reason=Reason.NO_TRADE)
            now = trade.seen = self._clock()
            if option is not None and not trade.advise:
                return self._pick(trade, option)
            return self._guard(trade, lambda: self._replace(trade, now))

    def offers(self) -> Step:
        """
        List a few other offers with their profit, without changing anything.

        :return: ``wait`` with up to three ``options`` for
            :meth:`another_offer`, or with the reason ``no_more_offers``. With
            ``auto_incoming`` off, the usual ``advise``.

        **Usage**

        .. code-block:: python

            from wttd import BotSettings, PriceBook, TradeBot, TradeRules
            from wttd import WttdClient

            settings = BotSettings(rules=TradeRules(wishlist={"BTR-80": 1}))
            with WttdClient() as wttd:
                bot = TradeBot(PriceBook(wttd), settings)
                bot.open("SomePlayer", {"Gold Rush": 2, "Ice Lake": 1}, "BTR-80")
                for option in bot.offers().options:
                    print(option.give, option.trade.profit)
        """
        with self._lock:
            trade = self._trade
            if trade is None:
                return Step(command=Command.IDLE, reason=Reason.NO_TRADE)
            now = trade.seen = self._clock()
            return self._guard(trade, lambda: self._list_offers(trade, now))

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
            window = self._read(window)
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
                trade.approved = None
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
                numbers = trade.decision.trade if trade.decision else None
                approved = trade.approved == trade.revision
                loss = -numbers.profit if approved and numbers else 0
                self._memory.complete(trade.player, loss)
                self._trade = None
            owned = {fold(n): count for n, count in self._named(inventory).items()}
            for name, wish in list(self._wishlist.items()):
                if owned.get(fold(self._name(name)), 0) >= wish.quantity:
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

    def _name(self, name: str) -> str:
        if not is_item_id(name):
            return name
        try:
            found = self._prices.find(name, PRICE_AGE).name
            self._prices.find(found, PRICE_AGE)
        except WttdError:
            return name
        return found

    def _learn(self, names: Iterable[str]) -> bool:
        unknown = [
            name
            for name in self._wishlist
            if is_item_id(name) and self._name(name) == name
        ]
        if not unknown:
            return False
        with contextlib.suppress(WttdError):
            self._prepare((), names)
        return any(self._name(name) != name for name in unknown)

    def _browses(self) -> bool:
        settings = self._settings
        return (
            settings.just_profit
            or settings.collect_vehicles
            or settings.collect_weapons
        )

    def _prepare(
        self, needed: Iterable[str], others: Iterable[str], idle: bool = False
    ) -> bool:
        started = self._clock()
        needed, others = list(needed), list(others)
        names = [*needed, *others]
        if len(self._prices.missing(names, PRICE_AGE)) > _FEW_NAMES:
            try:
                if not self._prices.load_all(PRICE_AGE, _LOAD_TIME):
                    return False
            except WttdError:
                if any(self._prices.cached(name) is None for name in names):
                    raise
                return True
        needed = self._prices.missing(needed, PRICE_AGE)
        rest = self._prices.missing(others, PRICE_AGE)
        optional = len(rest) > _FEW_NAMES
        for name in [*needed, *(rest if idle or not optional else [])]:
            if self._clock() - started >= _LOAD_TIME:
                return optional and name not in needed
            with contextlib.suppress(ItemNotFoundError):
                self._prices.find(name, PRICE_AGE)
            if self._prices.missing([name], PRICE_AGE):
                break
        return True

    def _prepared(self, trade: _Trade, names: Iterable[str]) -> bool:
        if not self._prepare(names, trade.inventory):
            trade.since = self._clock()
            return False
        if not trade.prepared:
            trade.prepared = True
            trade.rules = self._rules(trade.inventory)
        return True

    def _payable(self, inventory: Mapping[str, int]) -> dict[str, int]:
        unpriced = set(self._prices.missing(inventory, PRICE_AGE))
        return {name: n for name, n in inventory.items() if name not in unpriced}

    def _named(self, items: Mapping[str, int]) -> dict[str, int]:
        named: dict[str, int] = {}
        for name, count in items.items():
            known = self._name(name)
            named[known] = named.get(known, 0) + count
        return named

    def _read(self, window: TradeWindow) -> TradeWindow:
        return replace(
            window, give=self._named(window.give), receive=self._named(window.receive)
        )

    def _judge(self, age: float = PRICE_AGE) -> Judge:
        return Judge(
            lambda name: self._prices.find(name, age),
            self._prices.history,
            lambda item: self._prices.is_stale(item, age),
        )

    def _budget(self) -> float | None:
        most = self._settings.max_session_loss
        return None if most is None else max(0.0, most - self._memory.lost)

    def _rules(self, inventory: Mapping[str, int]) -> TradeRules:
        rules = self._settings.rules
        owned = {fold(name): count for name, count in inventory.items()}
        reserve = dict(rules.reserve)
        missing = {}
        for name, wish in self._wishlist.items():
            name = self._name(name)
            reserve[name] = max(reserve.get(name, 0), wish.quantity)
            count = wish.quantity - owned.get(fold(name), 0)
            if count > 0:
                missing[name] = replace(wish, quantity=count)
        for name, quantity in self._acquired.items():
            reserve[name] = max(reserve.get(name, 0), quantity)
        return replace(rules, wishlist=missing, reserve=reserve)

    def _ask(self, trade: _Trade, targets: Mapping[str, int]) -> Step:
        if not self._prepared(trade, targets):
            return self._step(Command.WAIT, Reason.LOADING_PRICES)
        trade.targets = self._pays(trade, targets)
        if not trade.targets:
            return self._decline(trade, Reason.WRONG_ITEM)
        return self._build(trade, _basis_of("items", trade.targets))

    def _pays(self, trade: _Trade, items: Mapping[str, int]) -> _Wanted:
        rules = trade.rules
        wishes = {fold(name): wish for name, wish in rules.wishes.items()}
        wished = any(
            count > 0 and fold(name) in wishes for name, count in items.items()
        )
        for_profit = self._settings.just_profit and not wished
        paid = {}
        for name, count in items.items():
            key = fold(name)
            if count <= 0:
                continue
            if key in wishes:
                if not self._settings.pay_for_extra_copies:
                    count = min(count, wishes[key].quantity)
                paid[key] = (name, count)
            elif not wished and self._is_new(name, trade.inventory, rules):
                paid[key] = (name, count if self._settings.pay_for_extra_copies else 1)
            elif for_profit and not self._is_filler(name, rules):
                paid[key] = (name, count)
        return paid

    def _is_new(
        self, name: str, inventory: Mapping[str, int], rules: TradeRules
    ) -> bool:
        settings = self._settings
        if not (settings.collect_vehicles or settings.collect_weapons):
            return False
        if any(count and fold(n) == fold(name) for n, count in inventory.items()):
            return False
        item = self._prices.cached(name)
        if item is None or item.value is None or is_junk(item, rules):
            return False
        return (settings.collect_vehicles and is_vehicle(item)) or (
            settings.collect_weapons and is_weapon(item)
        )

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
        new = [self._is_new(name, trade.inventory, rules) for name, _ in paid.values()]
        if not new or not all(new):
            rules = self._for_profit(rules, self._leaders(trade))
        return _protecting(rules, tuple(trade.inventory)) if any(new) else rules

    def _for_profit(self, rules: TradeRules, leaders: tuple[str, ...]) -> TradeRules:
        least = max(rules.min_profit_percent, self._settings.just_profit_percent)
        return _protecting(replace(rules, min_profit_percent=least), leaders)

    def _leaders(self, trade: _Trade) -> tuple[str, ...]:
        if trade.leaders is None:
            trade.leaders = self._most_valuable(trade.inventory)
        return trade.leaders

    def _most_valuable(self, inventory: Mapping[str, int]) -> tuple[str, ...]:
        found = []
        for name, count in inventory.items():
            if not count or not self._settings.protect_top:
                continue
            try:
                item = self._prices.find(name, PRICE_AGE)
            except ItemNotFoundError:
                continue
            if is_vehicle(item) and item.value:
                found.append((-item.value, name))
        return tuple(name for _, name in sorted(found)[: self._settings.protect_top])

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
    ) -> tuple[str, tuple[str, ...]] | None:
        rules = self._rules(inventory)
        wishes = {fold(name): wish for name, wish in rules.wishes.items()}
        kept = {fold(self._name(name)) for name in rules.keep}
        wished: list[_Candidate] = []
        new: list[_Candidate] = []
        others: list[_Candidate] = []
        for player, items in players.items():
            last = self._memory.met_at(player)
            if now - last < self._settings.player_cooldown:
                continue
            fits = sum(fold(name) in wishes for name, n in items.items() if n > 0)
            for name, count in items.items():
                item = self._prices.cached(name)
                if count <= 0 or item is None or item.value is None:
                    continue
                refusal = self._memory.refusal(player, [fold(name)])
                if refusal and refusal.count >= self._settings.max_refusals:
                    continue
                if wish := wishes.get(fold(name)):
                    value = -wish.priority, -item.value, -fits, last
                    wished.append((value, player, item.name))
                    continue
                if self._is_new(name, inventory, rules):
                    new.append(((-item.value, last), player, item.name))
                elif (
                    self._settings.just_profit
                    and fold(name) not in kept
                    and not is_junk(item, rules)
                    and not is_random_skin(item, rules)
                ):
                    rank = -item.demand, -item.value, last
                    others.append((rank, player, item.name))
        payable = self._payable(inventory)
        leaders = self._most_valuable(inventory) if others else ()
        for found, judged in (
            (wished, rules),
            (new, _protecting(rules, tuple(inventory))),
            (others, self._for_profit(rules, leaders)),
        ):
            affordable: dict[str, bool] = {}
            for _, player, name in sorted(found):
                if name not in affordable:
                    affordable[name] = self._can_pay(payable, [name], medals, judged)
                if not affordable[name]:
                    continue
                targets = [name]
                for _, owner, other in sorted(found if found is wished else ()):
                    if owner != player or other in targets:
                        continue
                    bundle = [*targets, other]
                    if self._memory.refusal(player, map(fold, bundle)):
                        continue
                    if self._can_pay(payable, bundle, medals, judged):
                        targets = bundle
                return player, tuple(targets)
        return None

    def _can_pay(
        self,
        inventory: Mapping[str, int],
        targets: Sequence[str],
        medals: int,
        rules: TradeRules,
    ) -> bool:
        plan = self._judge().suggest(
            inventory,
            dict.fromkeys(targets, 1),
            rules=rules,
            medals=medals,
            loss_budget=self._budget(),
        )
        return plan.action is Action.OFFER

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
        moved = trade.window is None or (
            (window.give, window.give_medals)
            != (trade.window.give, trade.window.give_medals)
        )
        if trade.placed and moved:
            trade.by_hand = not self._matches(trade, window)
            placing = placing or trade.by_hand
        if trade.approved is not None or trade.asked is not None or placing:
            trade.since = now
        if window != trade.window and not trade.advise:
            trade.options = ()
            trade.decision = None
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
            waited = now - trade.since
            if waited > _PATIENCE and (better := self._add_for_extras(trade, window)):
                return better
            if waited > settings.ready_timeout:
                return self._decline(trade, Reason.TIMEOUT)
            test = settings.test_mode
            reason = Reason.TEST_MODE if test else Reason.AWAITING_PARTNER
            return self._step(Command.WAIT, reason)
        if trade.asked == trade.revision:
            if now - trade.since > _REVIEW_TIMEOUT:
                return self._decline(trade, Reason.REVIEW_TIMEOUT)
            return self._step(Command.WAIT, Reason.AWAITING_USER)
        if now - trade.opened > _TRADE_TIMEOUT and not trade.by_hand:
            return self._decline(trade, Reason.TOO_MANY_CHANGES)
        expired = now - trade.since > settings.item_timeout
        if now - trade.changed_at < settings.settle_time:
            if expired:
                return self._decline(trade, Reason.TIMEOUT)
            return self._step(Command.WAIT, Reason.SETTLING)
        started = trade.prepared
        if not self._prepared(trade, [*window.receive, *trade.requested]):
            return self._step(Command.WAIT, Reason.LOADING_PRICES)
        if trade.requested and not started:
            return self._ask(trade, {name: 1 for name, _ in trade.targets.values()})
        if trade.by_hand:
            return self._judge_by_hand(trade, window, now, expired)
        theirs = bool(window.receive or window.receive_medals)
        if trade.extras and not _covers(self._extras(trade, window), trade.extras):
            return self._restore(trade)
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
        quiet = now - trade.changed_at > _PATIENCE
        if theirs and not basis and quiet:
            other = self._add_for_extras(trade, window)
            if other is not None:
                return other
        if unanswered or trade.offer is None or not theirs or not basis:
            if expired:
                return self._decline(trade, Reason.TIMEOUT)
            return self._step(Command.WAIT, Reason.WAITING_FOR_ITEM)
        return self._verdict(trade, window, now)

    def _judge_by_hand(
        self, trade: _Trade, window: TradeWindow, now: float, expired: bool
    ) -> Step:
        if expired:
            return self._decline(trade, Reason.TIMEOUT)
        gives = window.give or window.give_medals
        receives = window.receive or window.receive_medals
        if gives and receives and trade.judged != trade.revision:
            trade.judged = trade.revision
            decision = trade.decision = self._evaluate(trade, window)
            self._record(trade, "verdict")
            if decision.action is Action.ACCEPT:
                trade.approved, trade.since = trade.revision, now
                return self._approve()
            if decision.action is Action.REVIEW:
                trade.asked, trade.since = trade.revision, now
                return self._step(Command.ASK_USER, decision.reason)
        return self._step(Command.WAIT, Reason.USER_OFFER)

    def _basis(self, trade: _Trade, window: TradeWindow) -> _Basis | None:
        theirs = window.receive or window.receive_medals
        if trade.incoming and theirs and self._gift(trade, window):
            return "gift", ()
        if paid := self._pays(trade, window.receive):
            return _basis_of("items", paid)
        if trade.basis and trade.basis[0] == "extras":
            return trade.basis
        if trade.incoming:
            sells = trade.rules.sell or self._settings.just_profit
            if sells and window.receive_medals:
                return "sell", (("medals", window.receive_medals),)
            return None
        if trade.offer is None and trade.targets:
            return _basis_of("items", trade.targets)
        return None

    def _gift(self, trade: _Trade, window: TradeWindow) -> Decision | None:
        judge = self._judge()
        medals = window.receive_medals
        inventory = self._payable(trade.inventory)
        gift = judge.gift(
            inventory, window.receive, receive_medals=medals, rules=trade.rules
        )
        if gift is None or gift.action is not Action.OFFER:
            return gift
        paid = self._pays(trade, window.receive)
        kept = self._rules_for(trade, paid) if paid else trade.rules
        rules = replace(trade.rules, reserve=kept.reserve)
        rules = _protecting(rules, self._leaders(trade))
        return judge.gift(inventory, window.receive, receive_medals=medals, rules=rules)

    def _evaluate(self, trade: _Trade, window: TradeWindow) -> Decision:
        return self._judge(READY_PRICE_AGE).decide(
            window.give,
            window.receive,
            give_medals=window.give_medals,
            receive_medals=window.receive_medals,
            rules=self._rules_for(trade, self._pays(trade, window.receive)),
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
        if not trade.requested or not trade.targets:
            return False
        wishes = {fold(name) for name in trade.rules.wishlist}
        paid = {n: c for n, (_, c) in self._pays(trade, window.receive).items()}
        asked = {name: count for name, (_, count) in trade.targets.items()}
        if any(paid.get(name, 0) < count for name, count in asked.items()):
            return False
        return all(paid[n] == asked.get(n) for n in paid.keys() & wishes)

    def _owes(self, trade: _Trade, window: TradeWindow) -> bool:
        if not self._settings.pay_for_extra_copies:
            return False
        return any(
            count > trade.targets[key][1]
            for key, (_, count) in self._pays(trade, window.receive).items()
            if key in trade.targets
        )

    def _advise(self, trade: _Trade, window: TradeWindow, now: float) -> Step:
        if now - trade.changed_at < self._settings.settle_time:
            return self._step(Command.WAIT, Reason.SETTLING)
        if not window.receive and not window.receive_medals:
            return self._step(Command.WAIT, Reason.WAITING_FOR_ITEM)
        if not self._prepared(trade, window.receive):
            return self._step(Command.WAIT, Reason.LOADING_PRICES)
        if trade.advised != trade.revision:
            trade.offers = []
            self._judge_incoming(trade, window)
            trade.advised = trade.revision
            self._record(trade, "advice")
        return self._step(Command.ADVISE, trade.advice)

    def _judge_incoming(self, trade: _Trade, window: TradeWindow) -> None:
        judge = self._judge()
        inventory = self._payable(trade.inventory)
        options: list[Decision] = []
        refusal = None
        if gift := self._gift(trade, window):
            if gift.action is Action.OFFER:
                options.append(gift)
            else:
                refusal = gift
        while not gift and not refusal and len(options) < _OPTIONS:
            plan = judge.suggest(
                inventory,
                window.receive,
                receive_medals=window.receive_medals,
                rules=trade.rules,
                tried=[*trade.offers, *(option.give for option in options)],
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
        if options or not trade.offers:
            trade.options = tuple(options)
        trade.offers += [dict(option.give) for option in options]
        trade.decision = verdict or (None if options else refusal)
        trade.advice = refusal.reason if refusal and not options else Reason.OK

    def _verdict(self, trade: _Trade, window: TradeWindow, now: float) -> Step:
        decision = self._evaluate(trade, window)
        trade.decision = decision
        self._record(trade, "verdict")
        if decision.action is Action.ACCEPT:
            trade.approved, trade.since = trade.revision, now
            return self._approve()
        if decision.action is Action.REVIEW:
            trade.asked, trade.since = trade.revision, now
            return self._step(Command.ASK_USER, decision.reason)
        priced = decision.reason in _PRICE_REASONS
        if priced and trade.extras:
            return self._restore(trade)
        if priced and (basis := self._basis(trade, window)):
            return self._build(trade, basis)
        return self._decline(trade, decision.reason)

    def _approve(self) -> Step:
        if self._settings.test_mode:
            return self._step(Command.WAIT, Reason.TEST_MODE)
        return self._step(Command.READY, Reason.OK)

    def _replace(self, trade: _Trade, now: float) -> Step:
        window = trade.window or TradeWindow()
        if trade.advise:
            shown = len(trade.offers)
            if trade.advised != trade.revision:
                return self._advise(trade, window, now)
            if not self._gift(trade, window):
                self._judge_incoming(trade, window)
            if len(trade.offers) == shown:
                return self._step(Command.WAIT, Reason.NO_MORE_OFFERS)
            return self._step(Command.ADVISE, Reason.OK)
        if trade.offer is None or trade.basis is None:
            return self._step(Command.WAIT, Reason.WAITING_FOR_ITEM)
        if trade.extras:
            step = self._add_for_extras(trade, window, again=True)
            return step or self._step(Command.WAIT, Reason.NO_MORE_OFFERS)
        basis, tried, paid = self._current(trade, window, trade.basis)
        decision = _varied(lambda shown: self._plan(trade, basis, shown)[0], tried)
        if basis[0] == "gift" or decision.action is not Action.OFFER:
            return self._step(Command.WAIT, Reason.NO_MORE_OFFERS)
        return self._put(trade, basis, tried, decision, paid)

    def _current(
        self, trade: _Trade, window: TradeWindow, last: _Basis
    ) -> tuple[_Basis, list[dict[str, int]], _Wanted]:
        basis = self._basis(trade, window) or last
        paid = trade.targets
        if basis[0] == "items":
            paid = self._pays(trade, window.receive) or paid
        return basis, trade.offers if basis == trade.basis else [], paid

    def _list_offers(self, trade: _Trade, now: float) -> Step:
        window = trade.window or TradeWindow()
        if trade.advise:
            return self._advise(trade, window, now)
        if trade.offer is None or trade.basis is None:
            return self._step(Command.WAIT, Reason.WAITING_FOR_ITEM)
        basis, tried, _ = self._current(trade, window, trade.basis)
        options: list[Decision] = []
        while basis[0] != "gift" and not trade.extras and len(options) < _OPTIONS:
            shown = [*tried, *(dict(option.give) for option in options)]
            plan = _varied(lambda seen: self._plan(trade, basis, seen)[0], shown)
            if plan.action is not Action.OFFER:
                break
            options.append(plan)
        trade.options = tuple(options)
        reason = Reason.OK if options else Reason.NO_MORE_OFFERS
        return replace(self._step(Command.WAIT, reason), options=trade.options)

    def _pick(self, trade: _Trade, option: int) -> Step:
        window = trade.window or TradeWindow()
        if trade.basis is None or not 0 <= option < len(trade.options):
            return self._step(Command.WAIT, Reason.OUTDATED)
        basis, tried, paid = self._current(trade, window, trade.basis)
        return self._put(trade, basis, tried, trade.options[option], paid)

    def _extras(self, trade: _Trade, window: TradeWindow) -> _Wanted:
        asked = trade.base.targets if trade.base else trade.targets
        wishes = {fold(name) for name in trade.rules.wishlist}
        if not self._settings.pay_for_extras:
            return {}
        if not trade.requested and not asked.keys() & wishes:
            return {}
        extras = {}
        for name, count in window.receive.items():
            key = fold(name)
            if key in wishes or key in asked:
                continue
            try:
                item = self._prices.find(name, PRICE_AGE)
            except ItemNotFoundError:
                continue
            if item.value is not None and not self._is_filler(name, trade.rules):
                extras[key] = (name, count)
        return extras

    def _add_for_extras(
        self, trade: _Trade, window: TradeWindow, again: bool = False
    ) -> Step | None:
        if trade.offer is None or trade.offers_made >= _MAX_OFFERS:
            return None
        try:
            extras = self._extras(trade, window)
            if not extras or (extras == trade.extras_tried and not again):
                return None
            trade.extras_tried = extras
            return self._offer_for_extras(trade, window, extras, again)
        except WttdError:
            return None

    def _offer_for_extras(
        self, trade: _Trade, window: TradeWindow, extras: _Wanted, again: bool
    ) -> Step | None:
        base = trade.base or _Base(
            trade.offer or {},
            trade.offer_medals,
            trade.offer_value,
            trade.basis,
            trade.targets,
        )
        received = {fold(name) for name in window.receive}
        complete = bool(base.targets) and base.targets.keys() <= received
        kept = base.offer if complete else {}
        room = trade.rules.max_offer_items - sum(kept.values())
        if room < 1:
            return None
        rules = replace(
            self._for_profit(trade.rules, self._leaders(trade)),
            max_offer_items=room,
            medal_percent=0,
            allow_loss=False,
            allow_review=False,
            use_demand=True,
            accept_unrated=False,
            max_price_swing_percent=min(
                trade.rules.max_price_swing_percent or _EXTRA_PRICE_SWING,
                _EXTRA_PRICE_SWING,
            ),
        )
        given = {fold(name): count for name, count in kept.items()}
        left = {
            name: count - given.get(fold(name), 0)
            for name, count in self._payable(trade.inventory).items()
        }
        tried = trade.extra_offers if again else []
        plan = _varied(
            lambda shown: self._judge().suggest(
                left, dict(extras.values()), rules=rules, tried=shown
            ),
            tried,
        )
        if plan.action is not Action.OFFER:
            return None
        offer = {name: kept.get(name, 0) for name in kept}
        for name, count in plan.give.items():
            offer[name] = offer.get(name, 0) + count
        medals = base.medals if complete else 0
        if len(offer) > TRADE_SLOTS:
            return None
        whole = replace(window, give=offer, give_medals=medals)
        decision = self._evaluate(trade, whole)
        if decision.action is not Action.ACCEPT:
            return None
        trade.offers_made += 1
        basis = base.basis if complete else _basis_of("extras", extras)
        targets = base.targets if complete else extras
        planned = replace(decision, action=Action.OFFER, give=offer, give_medals=medals)
        step = self._put(trade, basis, trade.offers, planned, targets)
        trade.base, trade.extras, trade.extras_tried = base, extras, extras
        trade.extra_offers = [*tried, dict(plan.give)]
        return step

    def _restore(self, trade: _Trade) -> Step:
        base = trade.base
        assert base is not None
        if trade.offers_made >= _MAX_OFFERS:
            return self._decline(trade, Reason.TOO_MANY_CHANGES)
        trade.offers_made += 1
        decision = Decision(
            action=Action.OFFER,
            reason=Reason.OK,
            give=base.offer,
            give_medals=base.medals,
        )
        step = self._put(trade, base.basis, trade.offers, decision, base.targets)
        trade.offer_value = base.value
        return step

    def _for_sale(self, trade: _Trade) -> dict[str, int]:
        owned = self._payable(trade.inventory)
        if sell := {fold(self._name(name)) for name in trade.rules.sell}:
            return {name: n for name, n in owned.items() if fold(name) in sell}
        return {name: count - 1 for name, count in owned.items() if count > 1}

    def _build(self, trade: _Trade, basis: _Basis) -> Step:
        if trade.offers_made >= _MAX_OFFERS:
            return self._decline(trade, Reason.TOO_MANY_CHANGES)
        window = trade.window or TradeWindow()
        tried = trade.offers if basis == trade.basis else []
        decision, paid = self._plan(trade, basis, tried)
        if decision.action is Action.DECLINE and self._may_complete(
            trade, window, basis[0], paid, decision.reason
        ):
            trade.unanswered = trade.revision
            return self._step(Command.WAIT, Reason.WAITING_FOR_ITEM)
        if decision.action is Action.OFFER:
            trade.offers_made += 1
            return self._put(trade, basis, tried, decision, paid)
        trade.targets = paid
        trade.decision = decision
        if decision.action is not Action.REVIEW:
            return self._decline(trade, decision.reason)
        trade.basis, trade.offer, trade.offers = basis, None, tried
        trade.asked, trade.since = trade.revision, self._clock()
        self._record(trade, "verdict")
        return self._step(Command.ASK_USER, decision.reason)

    def _plan(
        self, trade: _Trade, basis: _Basis, tried: list[dict[str, int]]
    ) -> tuple[Decision, _Wanted]:
        window = trade.window or TradeWindow()
        kind = basis[0]
        paid: _Wanted = {}
        if kind == "gift":
            gift = self._gift(trade, window)
            decision = gift or Decision(action=Action.DECLINE, reason=Reason.NO_OFFER)
        else:
            inventory = self._for_sale(trade)
            if kind == "items":
                paid = self._pays(trade, window.receive) or trade.targets
                inventory = self._payable(trade.inventory)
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
        return decision, paid

    def _put(
        self,
        trade: _Trade,
        basis: _Basis | None,
        tried: list[dict[str, int]],
        decision: Decision,
        paid: _Wanted,
    ) -> Step:
        trade.approved = trade.asked = trade.base = None
        trade.extras, trade.extras_tried, trade.extra_offers = {}, {}, []
        trade.options = ()
        trade.targets = paid
        trade.decision = trade.plan = decision
        trade.basis = basis
        trade.offer = dict(decision.give)
        trade.offer_medals = decision.give_medals
        trade.offer_value = decision.trade.given if decision.trade else 0.0
        trade.offers = [*tried, trade.offer]
        trade.placed = trade.by_hand = False
        trade.since = self._clock()
        self._record(trade, "offer")
        return self._step(Command.PLACE, Reason.OFFER)

    def _refused_value(self, trade: _Trade, paid: _Wanted) -> float | None:
        if not trade.requested or paid.keys() != trade.requested:
            return None
        refusal = self._memory.refusal(trade.player, trade.requested)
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
        if trade.requested - received:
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
            decision=trade.plan if place else trade.decision,
            options=trade.options if command is Command.ADVISE else (),
            view=self._view(trade.window or TradeWindow()),
        )

    def _view(self, window: TradeWindow) -> TradeView:
        sides = []
        for offer in (window.give, window.receive):
            side = []
            for name, count in offer.items():
                item = self._prices.cached(name)
                value = item.value if item else None
                side.append(
                    ViewItem(
                        name=name,
                        quantity=count,
                        value=value,
                        demand=item.demand if item else None,
                        total=None if value is None else value * count,
                    )
                )
            sides.append(side)
        give, receive = sides
        given = [line.total for line in give if line.total is not None]
        received = [line.total for line in receive if line.total is not None]
        trade = None
        if len(given) == len(give) and len(received) == len(receive):
            trade = TradeResult(
                given=sum(given) + window.give_medals,
                received=sum(received) + appraise([], window.receive_medals),
            )
        return TradeView(
            give=tuple(give),
            receive=tuple(receive),
            give_medals=window.give_medals,
            receive_medals=window.receive_medals,
            trade=trade,
        )

    def _decline(self, trade: _Trade, reason: Reason) -> Step:
        step = self._step(Command.DECLINE, reason)
        self._end(trade, "declined", reason)
        return step

    def _end(self, trade: _Trade, result: str, reason: Reason | None = None) -> None:
        self._record(trade, "end", result, reason)
        self._memory.meet(trade.player)
        walked_away = result == "closed" or reason is Reason.TIMEOUT
        asked = trade.requested
        if walked_away and trade.placed and asked and asked <= trade.targets.keys():
            self._memory.refuse(trade.player, asked, trade.offer_value)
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
                "trade_id": trade.id,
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
                "action": decision.action if decision else None,
                "reason": reason or (decision.reason if decision else None),
                "result": result,
            }
        )


def _protecting(rules: TradeRules, leaders: tuple[str, ...]) -> TradeRules:
    reserve = dict(rules.reserve)
    for name in leaders:
        reserve[name] = max(reserve.get(name, 0), 1)
    return replace(rules, reserve=reserve)


def _varied(
    suggest: Callable[[list[dict[str, int]]], Decision], tried: list[dict[str, int]]
) -> Decision:
    first = suggest(tried)
    last = tried[-1] if tried else {}
    similar: list[dict[str, int]] = []
    plan = first
    while plan.action is Action.OFFER and len(similar) < _SIMILAR:
        if plan.give.keys() != last.keys():
            return plan
        similar.append(dict(plan.give))
        plan = suggest([*tried, *similar])
    return first


def _covers(present: _Wanted, paid: _Wanted) -> bool:
    return all(
        present.get(key, ("", 0))[1] >= count for key, (_, count) in paid.items()
    )


def _basis_of(kind: str, paid: _Wanted) -> _Basis:
    return kind, tuple(sorted((key, count) for key, (_, count) in paid.items()))


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
