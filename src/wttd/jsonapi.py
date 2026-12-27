import os
from collections.abc import Callable
from typing import Any

from .client import WttdClient
from .exceptions import (
    AmbiguousItemError,
    ItemNotFoundError,
    RateLimitError,
    UnpricedItemError,
    WttdError,
)
from .trading import Judge, PriceBook, TradeBot
from .trading.price_book import PRICE_AGE
from .types import TRADE_SLOTS, BotSettings, Decision, TradeWindow
from .utils import to_dict

_WINDOW = {"give", "receive", "give_medals", "receive_medals"}
_FIELDS: dict[str, tuple[set[str], set[str]]] = {
    "decide": (
        {"give", "receive"},
        {"give_medals", "receive_medals", "settings", "inventory"},
    ),
    "suggest": (
        {"inventory", "receive"},
        {"receive_medals", "settings", "tried", "medals"},
    ),
    "settings": ({"settings"}, set()),
    "load": (set(), {"names", "max_age"}),
    "choose": ({"players", "inventory"}, {"medals"}),
    "open": ({"player", "inventory"}, {"target", "medals"}),
    "update": ({"give", "receive"}, {"give_medals", "receive_medals", "trade_id"}),
    "offers": (set(), {"trade_id"}),
    "another_offer": (set(), {"option", "trade_id"}),
    "review": ({"trade_id", "revision", "accept"}, set()),
    "confirm": ({"trade_id", "revision", "give", "receive"}, _WINDOW),
    "finish": ({"inventory"}, {"trade_id"}),
    "close": (set(), {"trade_id"}),
}
_MAX_SIDE_NAMES = 50
_MAX_INVENTORY_NAMES = 500
_MAX_PLAYERS = 100
_MAX_NAME_LENGTH = 100
_LOAD_TIME = 2.0
_ERROR_CODES: tuple[tuple[type[Exception], str], ...] = (
    (AmbiguousItemError, "ambiguous_item"),
    (ItemNotFoundError, "item_not_found"),
    (UnpricedItemError, "unpriced_item"),
    (RateLimitError, "rate_limited"),
    (WttdError, "website_error"),
)


class OutdatedTradeError(ValueError):
    """The request is about a trade that is no longer open."""


def error_dict(error: Exception) -> dict[str, Any]:
    """Describe an error with a code for programs and a message for people."""
    code = "invalid_request"
    if isinstance(error, OutdatedTradeError):
        code = "outdated_trade"
    for kind, name in _ERROR_CODES:
        if isinstance(error, kind):
            code = name
            break
    return {
        "code": code,
        "message": str(error),
        "suggestions": getattr(error, "suggestions", []),
    }


class JsonApi:
    """
    The library behind a JSON interface, for scripts in other languages.

    One instance holds one :class:`~wttd.TradeBot` and one
    :class:`~wttd.PriceBook`, so keep it for the whole session.
    ``docs/json.md`` lists the requests.

    :param client: Client used to fetch prices.
    :param prices_file: JSON file to keep prices in between runs.
    :param memory_file: JSON file to keep cooldowns, refusals and losses in
        between runs.
    :param log: Called with a record of every offer, verdict and outcome.

    **Usage**

    .. code-block:: python

        from wttd import JsonApi, WttdClient

        with WttdClient() as wttd:
            api = JsonApi(wttd)
            answer = api.handle({"inventory": {"Money": 4}, "receive": {"Ice Lake": 1}})
            print(answer["ok"], answer["result"]["give"])
    """

    def __init__(
        self,
        client: WttdClient,
        prices_file: str | os.PathLike[str] | None = None,
        memory_file: str | os.PathLike[str] | None = None,
        *,
        log: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self._prices = PriceBook(client, prices_file)
        self._settings = BotSettings()
        self._bot = TradeBot(self._prices, log=log, memory=memory_file)

    def handle(self, request: object) -> dict[str, Any]:
        """
        Answer one request.

        It does not raise. An answer is ``{"ok": true, "result": ...}`` or
        ``{"ok": false, "error": ...}``, always with the ``op`` and the ``id`` of
        the request.

        :param request: The request, as ``json.loads`` returns it.
        :return: The answer, ready for ``json.dumps``.

        **Usage**

        .. code-block:: python

            from wttd import JsonApi, WttdClient

            with WttdClient() as wttd:
                print(JsonApi(wttd).handle({"op": "close"}))
        """
        table = request if isinstance(request, dict) else {}
        default = "suggest" if "inventory" in table else "decide"
        op = table.get("op", default) if table else None
        answer = {"ok": True, "op": op, "id": table.get("id")}
        try:
            return {**answer, "result": self._dispatch(op, request)}
        except (ValueError, OverflowError, WttdError) as error:
            return {**answer, "ok": False, "error": error_dict(error)}

    def _dispatch(self, op: object, request: object) -> dict[str, Any]:
        if not isinstance(request, dict) or not request:
            raise ValueError("the request must be a JSON object with fields")
        if isinstance(request.get("id"), dict | list):
            raise ValueError("id must be a number or a text")
        if not isinstance(op, str) or op not in _FIELDS:
            raise ValueError(f"unknown op: {op!r}")
        required, optional = _FIELDS[op]
        given = request.keys() - {"op", "id"}
        if unknown := given - required - optional:
            raise ValueError(f"unknown field: {', '.join(sorted(unknown))}")
        if missing := required - given:
            raise ValueError(f"missing field: {', '.join(sorted(missing))}")
        if op in ("decide", "suggest"):
            return to_dict(self._stateless(op, request))
        return self._session(op, request)

    def _stateless(self, op: str, request: dict[str, Any]) -> Decision:
        settings = self._settings
        if "settings" in request:
            settings = _settings(request["settings"])
        judge = Judge(
            lambda name: self._prices.find(name, PRICE_AGE),
            self._prices.history,
            lambda item: self._prices.is_stale(item, PRICE_AGE),
        )
        receive = _items(request["receive"], "receive", _MAX_SIDE_NAMES)
        receive_medals = _count(request.get("receive_medals", 0), "receive_medals")
        if op == "decide":
            return judge.decide(
                _items(request["give"], "give", _MAX_SIDE_NAMES),
                receive,
                give_medals=_count(request.get("give_medals", 0), "give_medals"),
                receive_medals=receive_medals,
                rules=settings.rules,
                inventory=_inventory(request) if "inventory" in request else None,
            )
        tried = request.get("tried", [])
        if not isinstance(tried, list):
            raise ValueError("tried must be a list of offers")
        return judge.suggest(
            _items(request["inventory"], "inventory", _MAX_INVENTORY_NAMES),
            receive,
            receive_medals=receive_medals,
            rules=settings.rules,
            tried=[_items(offer, "tried", _MAX_SIDE_NAMES) for offer in tried],
            medals=_count(request.get("medals", 0), "medals"),
        )

    def _session(self, op: str, request: dict[str, Any]) -> dict[str, Any]:
        bot = self._bot
        if op == "settings":
            self._settings = _settings(request["settings"])
            bot.configure(self._settings)
            return to_dict(self._settings)
        if op == "load":
            age = _count(request.get("max_age", int(PRICE_AGE)), "max_age")
            if "names" not in request:
                done = self._prices.load_all(age, _LOAD_TIME)
                return {"unknown": [], "done": done}
            names = request["names"]
            if not isinstance(names, list) or len(names) > _MAX_INVENTORY_NAMES:
                raise ValueError(
                    f"names must be a list of at most {_MAX_INVENTORY_NAMES}"
                )
            wanted = [_text(name, "names") for name in names]
            return {"unknown": self._prices.load(wanted, age), "done": True}
        if "trade_id" in request and request["trade_id"] != bot.trade_id:
            raise OutdatedTradeError("this trade is no longer open")
        if op == "choose":
            players = _table(request["players"], "players")
            if len(players) > _MAX_PLAYERS:
                raise ValueError(f"players has more than {_MAX_PLAYERS} entries")
            owned = {
                name: _items(items, "players", _MAX_INVENTORY_NAMES)
                for name, items in players.items()
            }
            return to_dict(
                bot.choose(owned, _inventory(request), medals=_medals(request))
            )
        if op == "open":
            return to_dict(
                bot.open(
                    _text(request["player"], "player"),
                    _inventory(request),
                    _targets(request.get("target")),
                    medals=_medals(request),
                )
            )
        if op == "update":
            return to_dict(bot.update(_window(request)))
        if op == "another_offer":
            option = request.get("option")
            return to_dict(
                bot.another_offer(None if option is None else _count(option, "option"))
            )
        if op == "offers":
            return to_dict(bot.offers())
        if op == "review":
            accept = request["accept"]
            if not isinstance(accept, bool):
                raise ValueError("accept must be true or false")
            return to_dict(bot.review(_count(request["revision"], "revision"), accept))
        if op == "confirm":
            revision = _count(request["revision"], "revision")
            return {"confirmed": bot.confirm(revision, _window(request))}
        if op == "finish":
            wishlist = bot.finish(_inventory(request))
            return {
                "wishlist": {name: to_dict(wish) for name, wish in wishlist.items()},
                "session_loss": int(bot.session_loss),
            }
        closed = bot.trade_id is not None
        bot.close()
        return {"closed": closed}


def _settings(value: object) -> BotSettings:
    table = dict(_table(value, "settings"))
    for name in ("wishlist", "reserve"):
        if table.get(name) == []:
            table[name] = {}
    return BotSettings.create(**table)


def _table(value: object, field: str) -> dict[str, Any]:
    if value == []:
        return {}
    if not isinstance(value, dict):
        raise ValueError(f"{field} must be an object")
    return value


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a name")
    if len(value) > _MAX_NAME_LENGTH:
        raise ValueError(f"{field} is too long")
    return value


def _targets(value: object) -> list[str] | None:
    if value is None:
        return None
    names = value if isinstance(value, list) else [value]
    if not 0 < len(names) <= TRADE_SLOTS:
        raise ValueError(f"target must be a name or a list of up to {TRADE_SLOTS}")
    return [_text(name, "target") for name in names]


def _count(value: object, field: str) -> int:
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError(f"{field} must be a whole number, 0 or more")
    return value


def _items(value: object, field: str, most: int) -> dict[str, int]:
    table = _table(value, field)
    if len(table) > most:
        raise ValueError(f"{field} has more than {most} items")
    return {
        _text(name, field): _count(count, f"{field}: {name!r}")
        for name, count in table.items()
    }


def _medals(request: dict[str, Any]) -> int:
    return _count(request.get("medals", 0), "medals")


def _inventory(request: dict[str, Any]) -> dict[str, int]:
    return _items(request["inventory"], "inventory", _MAX_INVENTORY_NAMES)


def _window(request: dict[str, Any]) -> TradeWindow:
    return TradeWindow(
        _items(request["give"], "give", _MAX_SIDE_NAMES),
        _items(request["receive"], "receive", _MAX_SIDE_NAMES),
        _count(request.get("give_medals", 0), "give_medals"),
        _count(request.get("receive_medals", 0), "receive_medals"),
    )
