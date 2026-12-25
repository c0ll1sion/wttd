import argparse
import io
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict
from typing import Any

from ..client import WttdClient
from ..enums import Currency, TimeRange
from ..exceptions import AccessDeniedError, WttdError
from ..jsonapi import JsonApi
from .formatting import (
    format_update,
    print_items,
    print_json,
    update_dict,
)


def search(client: WttdClient, args: argparse.Namespace) -> None:
    print_items(client.search(args.query), args.json)


def item(client: WttdClient, args: argparse.Namespace) -> None:
    fields = asdict(client.find(args.name))
    if args.json:
        print_json(fields)
        return
    for field, value in fields.items():
        print(f"{field:<12} {'-' if value is None else value}")


def top(client: WttdClient, args: argparse.Namespace) -> None:
    print_items(client.top_items(Currency(args.by)), args.json)


def worth(client: WttdClient, args: argparse.Namespace) -> None:
    lookup = client.worth_at_least if args.at_least else client.worth_at_most
    print_items(lookup(args.name), args.json)


def history(client: WttdClient, args: argparse.Namespace) -> None:
    points = client.price_history(args.name, TimeRange(args.range))
    if args.json:
        print_json([asdict(point) for point in points])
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
        print_json([update_dict(update) for update in recent])
        return
    for update in recent:
        print(format_update(update))


def watch(client: WttdClient, args: argparse.Namespace) -> None:
    def report(error: WttdError) -> None:
        # A refusal will not pass by itself: stop instead of asking again.
        if isinstance(error, AccessDeniedError):
            raise error
        print(f"wttd: {error}; still watching", file=sys.stderr, flush=True)

    for update in client.watch_updates(interval=args.interval, on_error=report):
        if args.json:
            print_json(update_dict(update))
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
        print_json(
            {
                **asdict(result),
                "profit_percent": percent,
                "verdict": result.verdict,
            }
        )
        return
    share = "" if percent is None else f" ({percent:+.1f}%)"
    print(f"give     {result.given}")
    print(f"receive  {result.received}")
    print(f"profit   {result.profit:+}{share}")
    print(f"verdict  {result.verdict}")


def quote(client: WttdClient, args: argparse.Namespace) -> None:
    current = client.quote()
    if args.json:
        print_json(asdict(current))
        return
    print(current.text)


def auto(client: WttdClient, args: argparse.Namespace) -> None:
    # One JSON request per line in, one JSON answer per line out.
    if isinstance(sys.stdin, io.TextIOWrapper):
        sys.stdin.reconfigure(encoding="utf-8-sig", errors="replace")

    def log(record: dict[str, Any]) -> None:
        line = json.dumps(record)
        if args.log:
            with open(args.log, "a", encoding="utf-8") as file:
                print(line, file=file)
        else:
            print(line, file=sys.stderr, flush=True)

    api = JsonApi(client, args.prices, log=log)
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            request = json.loads(line)
        except (ValueError, RecursionError):
            error = "the line is not JSON"
            print_json({"action": "error", "command": "wait", "error": error})
            continue
        print_json(api.handle(request))


def _offer(specs: Sequence[str]) -> dict[str, int]:
    # ["Name", "Name:2"] becomes {"Name": 3}.
    offer: dict[str, int] = {}
    for spec in specs:
        name, separator, quantity = spec.rpartition(":")
        if separator and quantity.isdecimal():
            count = int(quantity)
        else:
            name, count = spec, 1
        offer[name] = offer.get(name, 0) + count
    return offer
