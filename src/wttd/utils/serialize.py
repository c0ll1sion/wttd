from collections.abc import Mapping
from dataclasses import fields, is_dataclass
from datetime import datetime
from enum import Enum
from typing import Any

from ..types import BotSettings, PriceUpdate, TradeResult

_COMPUTED: dict[type, tuple[str, ...]] = {
    TradeResult: ("profit_percent", "verdict"),
    PriceUpdate: ("current", "previous", "change_percent"),
}


def to_dict(model: object) -> dict[str, Any]:
    """
    Turn any model of the library into plain data for ``json.dumps``.

    The keys are the names of the attributes and are always all there, ``None``
    where there is nothing. Numbers have at most two decimals and times are in
    ISO 8601. :class:`~wttd.BotSettings` become one flat table that
    :meth:`~wttd.BotSettings.create` accepts.

    :param model: An item, a decision, a step, settings or another model.
    :return: The plain data.
    :raises TypeError: If ``model`` is not a model.

    **Usage**

    .. code-block:: python

        import json

        from wttd import WttdClient, to_dict

        with WttdClient() as wttd:
            print(json.dumps(to_dict(wttd.find("Gold Rush"))))
    """
    if isinstance(model, type) or not is_dataclass(model):
        raise TypeError(f"{type(model).__name__} is not a model")
    names = [field.name for field in fields(model)]
    names += _COMPUTED.get(type(model), ())
    data = {name: _plain(getattr(model, name)) for name in names}
    if isinstance(model, BotSettings):
        return {**data.pop("rules"), **data}
    return data


def _plain(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, float):
        return int(value) if value.is_integer() else round(value, 2)
    if isinstance(value, Mapping):
        return {key: _plain(entry) for key, entry in value.items()}
    if isinstance(value, frozenset):
        return sorted(value)
    if isinstance(value, list | tuple):
        return [_plain(entry) for entry in value]
    return to_dict(value) if is_dataclass(value) else value
