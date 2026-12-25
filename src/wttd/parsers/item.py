from collections.abc import Mapping
from typing import Any

from ..types import Item
from .values import parse_value


def _parse_flag(value: object) -> bool:
    return value if isinstance(value, bool) else str(value).lower() in ("yes", "true")


def parse_item(data: Mapping[str, Any]) -> Item:
    raw_value = str(data["community_price"])
    return Item(
        id=data["id"],
        name=data["name"],
        description=data["description"],
        type=data["type"].lower(),
        rarity=data["rarity"].title(),
        value=parse_value(raw_value),
        raw_value=raw_value,
        robux_price=data["robux_price"],
        demand=float(data["demand"] or 0),
        year=data["year"],
        limited=_parse_flag(data["limited"]),
        animated=_parse_flag(data["animated"]),
        bullet_vfx=_parse_flag(data["bullet_VFX"]),
    )


def parse_items(payload: list[Mapping[str, Any]]) -> list[Item]:
    return [parse_item(data) for data in payload]
