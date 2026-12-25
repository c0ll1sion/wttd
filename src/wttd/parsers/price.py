from collections.abc import Mapping
from datetime import datetime
from operator import attrgetter
from typing import Any

from ..types import PricePoint, PriceUpdate


def _parse_points(data: list[Mapping[str, Any]]) -> list[PricePoint]:
    points = (
        PricePoint(at=datetime.fromisoformat(point["date"]), price=point["price"])
        for point in data
    )
    return sorted(points, key=attrgetter("at"))


def parse_history(payload: Mapping[str, Any]) -> list[PricePoint]:
    return _parse_points(payload["data"])


def parse_updates(payload: list[Mapping[str, Any]]) -> list[PriceUpdate]:
    return [
        PriceUpdate(
            item_id=data["id"],
            name=data["name"],
            history=tuple(_parse_points(data["history"])),
        )
        for data in payload
        if data["history"]
    ]
