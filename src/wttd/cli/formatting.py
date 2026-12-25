import json
from dataclasses import asdict
from datetime import datetime
from typing import Any

from ..types import Item, PriceUpdate


def print_json(data: Any) -> None:
    # ASCII escapes keep the output intact whatever the console encoding is.
    print(json.dumps(data, default=datetime.isoformat), flush=True)


def print_items(items: list[Item], as_json: bool) -> None:
    if as_json:
        print_json([asdict(item) for item in items])
        return
    if not items:
        print("No items found.")
        return
    width = max(len("NAME"), *(len(item.name) for item in items))
    print(f"{'NAME':<{width}}  {'VALUE':>10}  {'ROBUX':>7}  {'RARITY':<10}  DEMAND")
    for item in items:
        robux = "-" if item.robux_price is None else item.robux_price
        print(
            f"{item.name:<{width}}  {item.raw_value:>10}  {robux:>7}  "
            f"{item.rarity:<10}  {item.demand:g}"
        )


def update_dict(update: PriceUpdate) -> dict[str, Any]:
    return {
        "item_id": update.item_id,
        "name": update.name,
        "previous": update.previous.price,
        "current": update.current.price,
        "change_percent": update.change_percent,
        "at": update.current.at,
    }


def format_update(update: PriceUpdate) -> str:
    change = update.change_percent
    delta = "n/a" if change is None else f"{change:+.1f}%"
    return (
        f"{update.current.at:%Y-%m-%d %H:%M}Z  {update.name}: "
        f"{update.previous.price:g} -> {update.current.price:g} ({delta})"
    )
