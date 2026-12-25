import os
from collections.abc import Callable
from dataclasses import fields
from typing import Any

from .client import WttdClient
from .exceptions import WttdError
from .trading import Judge, PriceBook, TradeBot
from .types import BotSettings, Decision, Step, TradeRules, TradeWindow

_RULES = {f.name for f in fields(TradeRules)}
_BOT = {f.name for f in fields(BotSettings)} - {"rules"}
_WINDOW = {"give", "receive", "give_medals", "receive_medals"}
# For each operation: the fields it needs, then the ones it may have.
_FIELDS: dict[str, tuple[set[str], set[str]]] = {
    "decide": (
        {"give", "receive"},
        {"give_medals", "receive_medals", "settings"},
    ),
    "suggest": (
        {"inventory", "receive"},
        {"receive_medals", "settings", "max_items", "tried"},
    ),
    "settings": ({"settings"}, set()),
    "load": ({"names"}, {"max_age"}),
    "choose": ({"players", "inventory"}, set()),
    "open": ({"player", "inventory"}, {"target"}),
    "update": ({"give", "receive"}, {"give_medals", "receive_medals", "trade"}),
    "review": ({"trade", "revision", "accept"}, set()),
    "confirm": ({"trade", "revision", "give", "receive"}, _WINDOW),
    "finish": ({"inventory"}, {"trade"}),
    "close": (set(), {"trade"}),
}
_MAX_SIDE_NAMES = 50
_MAX_INVENTORY_NAMES = 500
_MAX_PLAYERS = 100
_MAX_NAME_LENGTH = 100


class JsonApi:
    """
    The library behind a JSON interface, for scripts in other languages.

    One instance holds one :class:`~wttd.TradeBot` and one
    :class:`~wttd.PriceBook`, so keep it for the whole session. The README
    lists the requests.

    :param client: Client used to fetch prices.
    :param prices_file: JSON file to keep prices in between runs.
    :param log: Called with a record of every offer, verdict and outcome.

    **Usage**

    .. code-block:: python

        from wttd import JsonApi, WttdClient

        with WttdClient() as wttd:
            api = JsonApi(wttd)
            answer = api.handle({"inventory": {"Money": 4}, "receive": {"Ice Lake": 1}})
            print(answer["action"], answer["give"])
    """

    def __init__(
        self,
        client: WttdClient,
        prices_file: str | os.PathLike[str] | None = None,
        *,
        log: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self._prices = PriceBook(client, prices_file)
        self._settings = BotSettings()
        self._bot = TradeBot(self._prices, log=log)

    def handle(self, request: object) -> dict[str, Any]:
        """
        Answer one request.

        It does not raise: a bad request or a website failure gives
        ``{"action": "error", "command": "wait"}``, which approves nothing.

        :param request: The request, as ``json.loads`` returns it.
        :return: The answer, ready for ``json.dumps``.

        **Usage**

        .. code-block:: python

            from wttd import JsonApi, WttdClient

            with WttdClient() as wttd:
                print(JsonApi(wttd).handle({"op": "close"}))
        """
        try:
            return self._dispatch(request)
        except (ValueError, OverflowError, WttdError) as error:
            return {"action": "error", "command": "wait", "error": str(error)}

    def _dispatch(self, request: object) -> dict[str, Any]:
        if not isinstance(request, dict):
            raise ValueError("the request must be a JSON object")
        default = "suggest" if "inventory" in request else "decide"
        op = request.get("op", default)
        if not isinstance(op, str) or op not in _FIELDS:
            raise ValueError(f"unknown op: {op!r}")
        required, optional = _FIELDS[op]
        given = request.keys() - {"op"}
        # A misspelled field must not silently fall back to a default.
        if unknown := given - required - optional:
            raise ValueError(f"unknown field: {', '.join(sorted(unknown))}")
        if missing := required - given:
            raise ValueError(f"missing field: {', '.join(sorted(missing))}")
        if op in ("decide", "suggest"):
            return _decision_dict(self._stateless(op, request))
        return self._session(op, request)

    def _stateless(self, op: str, request: dict[str, Any]) -> Decision:
        settings = _settings(request.get("settings", {}))
        age = settings.max_price_age
        judge = Judge(
            lambda name: self._prices.find(name, age),
            self._prices.history,
            lambda item: self._prices.is_stale(item, age),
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
            )
        tried = request.get("tried", [])
        if not isinstance(tried, list):
            raise ValueError("tried must be a list of offers")
        return judge.suggest(
            _items(request["inventory"], "inventory", _MAX_INVENTORY_NAMES),
            receive,
            receive_medals=receive_medals,
            rules=settings.rules,
            max_items=_count(request.get("max_items", settings.slots), "max_items"),
            tried=[_items(offer, "tried", _MAX_SIDE_NAMES) for offer in tried],
        )

    def _session(self, op: str, request: dict[str, Any]) -> dict[str, Any]:
        bot = self._bot
        if op == "settings":
            self._settings = _settings(request["settings"])
            bot.configure(self._settings)
            return {"ok": True}
        if op == "load":
            names = request["names"]
            if not isinstance(names, list) or len(names) > _MAX_INVENTORY_NAMES:
                raise ValueError(
                    f"names must be a list of at most {_MAX_INVENTORY_NAMES}"
                )
            age = _count(
                request.get("max_age", int(self._settings.max_price_age)), "max_age"
            )
            wanted = [_text(name, "names") for name in names]
            return {"unknown": self._prices.load(wanted, age)}
        # An answer about a trade that is over must not touch the current one.
        if "trade" in request and request["trade"] != bot.trade_id:
            return {"command": "wait", "reason": "outdated", "confirmed": False}
        if op == "choose":
            players = _table(request["players"], "players")
            if len(players) > _MAX_PLAYERS:
                raise ValueError(f"players has more than {_MAX_PLAYERS} entries")
            owned = {
                name: _items(items, "players", _MAX_INVENTORY_NAMES)
                for name, items in players.items()
            }
            return _step_dict(bot.choose(owned, _inventory(request)))
        if op == "open":
            return _step_dict(
                bot.open(
                    _text(request["player"], "player"),
                    _inventory(request),
                    None
                    if request.get("target") is None
                    else _text(request["target"], "target"),
                )
            )
        if op == "update":
            return _step_dict(bot.update(_window(request)))
        if op == "review":
            accept = request["accept"]
            if not isinstance(accept, bool):
                raise ValueError("accept must be true or false")
            return _step_dict(
                bot.review(_count(request["revision"], "revision"), accept)
            )
        if op == "confirm":
            revision = _count(request["revision"], "revision")
            return {"confirmed": bot.confirm(revision, _window(request))}
        if op == "finish":
            wishlist = bot.finish(_inventory(request))
            return {
                "wishlist": {
                    name: {"quantity": wish.quantity, "priority": wish.priority}
                    for name, wish in wishlist.items()
                }
            }
        bot.close()
        return {"ok": True}


def _settings(value: object) -> BotSettings:
    table = _table(value, "settings")
    if unknown := table.keys() - _RULES - _BOT:
        raise ValueError(f"unknown setting: {', '.join(sorted(unknown))}")
    rules = {name: table[name] for name in table.keys() & _RULES}
    # Lua sends an empty object as an empty list.
    for name in ("wishlist", "reserve"):
        if rules.get(name) == []:
            rules[name] = {}
    return BotSettings(
        rules=TradeRules(**rules),
        **{name: table[name] for name in table.keys() & _BOT},
    )


def _step_dict(step: Step) -> dict[str, Any]:
    return {
        "command": step.command,
        "reason": step.reason,
        "trade": step.trade_id,
        "revision": step.revision,
        "player": step.player,
        "targets": list(step.targets),
        "give": dict(step.give),
        "verdict": _decision_dict(step.decision) if step.decision else None,
    }


def _decision_dict(decision: Decision) -> dict[str, Any]:
    trade = decision.trade
    return {
        "action": decision.action,
        "reason": decision.reason,
        "give": dict(decision.give),
        "items": list(decision.items),
        "suggestions": list(decision.suggestions),
        "skipped": list(decision.skipped),
        "given": trade.given if trade else None,
        "received": trade.received if trade else None,
        "profit": trade.profit if trade else None,
        "profit_percent": trade.profit_percent if trade else None,
        "required_percent": decision.required_percent,
        "demand": {
            "give": _rounded(decision.give_demand),
            "receive": _rounded(decision.receive_demand),
        },
        "verdict": trade.verdict if trade else None,
    }


def _rounded(number: float | None) -> float | None:
    return None if number is None else round(number, 2)


def _table(value: object, field: str) -> dict[str, Any]:
    # Lua cannot tell an empty object from an empty array and sends "[]".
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


def _count(value: object, field: str) -> int:
    # Large whole numbers may arrive as floats, such as 1e+09.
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


def _inventory(request: dict[str, Any]) -> dict[str, int]:
    return _items(request["inventory"], "inventory", _MAX_INVENTORY_NAMES)


def _window(request: dict[str, Any]) -> TradeWindow:
    return TradeWindow(
        _items(request["give"], "give", _MAX_SIDE_NAMES),
        _items(request["receive"], "receive", _MAX_SIDE_NAMES),
        _count(request.get("give_medals", 0), "give_medals"),
        _count(request.get("receive_medals", 0), "receive_medals"),
    )
