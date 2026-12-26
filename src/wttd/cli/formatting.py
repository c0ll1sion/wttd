import json
from typing import Any

from ..types import Item, PriceUpdate
from ..utils import to_dict


def print_json(data: Any) -> None:
    print(json.dumps(data), flush=True)


def print_result(result: Any) -> None:
    """Print a model or a list of models as the answer of a command."""
    many = isinstance(result, list)
    data = [to_dict(entry) for entry in result] if many else to_dict(result)
    print_json({"ok": True, "result": data})


def print_items(items: list[Item], as_json: bool) -> None:
    if as_json:
        print_result(items)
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


def format_update(update: PriceUpdate) -> str:
    change = update.change_percent
    delta = "n/a" if change is None else f"{change:+.1f}%"
    return (
        f"{update.current.at:%Y-%m-%d %H:%M}Z  {update.name}: "
        f"{update.previous.price:g} -> {update.current.price:g} ({delta})"
    )
