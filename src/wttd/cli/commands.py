import argparse
import io
import json
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict
from typing import Any, TextIO

from ..client import WttdClient
from ..enums import Currency, TimeRange
from ..exceptions import AccessDeniedError, WttdError
from ..jsonapi import JsonApi, error_dict
from .formatting import (
    format_update,
    print_items,
    print_json,
    print_result,
)


def search(client: WttdClient, args: argparse.Namespace) -> None:
    print_items(client.search(args.query), args.json)


def item(client: WttdClient, args: argparse.Namespace) -> None:
    found = client.find(args.name)
    if args.json:
        print_result(found)
        return
    for field, value in asdict(found).items():
        print(f"{field:<12} {'-' if value is None else value}")


def top(client: WttdClient, args: argparse.Namespace) -> None:
    print_items(client.top_items(Currency(args.by)), args.json)


def worth(client: WttdClient, args: argparse.Namespace) -> None:
    lookup = client.worth_at_least if args.at_least else client.worth_at_most
    print_items(lookup(args.name), args.json)


def history(client: WttdClient, args: argparse.Namespace) -> None:
    points = client.price_history(args.name, TimeRange(args.range))
    if args.json:
        print_result(points)
        return
    if not points:
        print("No price points in this period.")
        return
    for point in points:
        print(f"{point.at:%Y-%m-%d %H:%M}Z  {point.price:g}")
    prices = [point.price for point in points]
    print(f"low {min(prices):g}, high {max(prices):g}, last {prices[-1]:g}")


def updates(client: WttdClient, args: argparse.Namespace) -> None:
    recent = client.recent_updates(args.limit)
    if args.json:
        print_result(recent)
        return
    for update in recent:
        print(format_update(update))


def watch(client: WttdClient, args: argparse.Namespace) -> None:
    def report(error: WttdError) -> None:
        if isinstance(error, AccessDeniedError):
            raise error
        if args.json:
            print_json({"ok": False, "error": error_dict(error)})
        else:
            print(f"wttd: {error}; still watching", file=sys.stderr, flush=True)

    for update in client.watch_updates(interval=args.interval, on_error=report):
        if args.json:
            print_result(update)
        else:
            print(format_update(update), flush=True)


def trade(client: WttdClient, args: argparse.Namespace) -> None:
    result = client.evaluate_trade(
        _offer(args.give),
        _offer(args.receive),
        give_medals=args.give_medals,
        receive_medals=args.receive_medals,
    )
    percent = result.profit_percent
    if args.json:
        print_result(result)
        return
    share = "" if percent is None else f" ({percent:+.1f}%)"
    print(f"give     {result.given}")
    print(f"receive  {result.received}")
    print(f"profit   {result.profit:+}{share}")
    print(f"verdict  {result.verdict}")


def auto(client: WttdClient, args: argparse.Namespace) -> None:
    if isinstance(sys.stdin, io.TextIOWrapper):
        sys.stdin.reconfigure(encoding="utf-8-sig", errors="replace")

    if args.log:
        with open(args.log, "a", encoding="utf-8") as file:
            _answer(JsonApi(client, args.prices, args.memory, log=_log_to(file)))
    else:
        _answer(JsonApi(client, args.prices, args.memory, log=_log_to(sys.stderr)))


def _log_to(file: TextIO) -> Callable[[dict[str, Any]], None]:
    return lambda record: print(json.dumps(record), file=file, flush=True)


def _answer(api: JsonApi) -> None:
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            request = json.loads(line)
        except (ValueError, RecursionError):
            error = {
                "code": "invalid_json",
                "message": "the line is not JSON",
                "suggestions": [],
            }
            print_json({"ok": False, "op": None, "id": None, "error": error})
            continue
        print_json(api.handle(request))


def _offer(specs: Sequence[str]) -> dict[str, int]:
    offer: dict[str, int] = {}
    for spec in specs:
        name, separator, quantity = spec.rpartition(":")
        if separator and quantity.isdecimal():
            count = int(quantity)
        else:
            name, count = spec, 1
        offer[name] = offer.get(name, 0) + count
    return offer
