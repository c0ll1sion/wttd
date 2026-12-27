import argparse
from typing import Any

from .._version import __version__
from ..enums import Currency, TimeRange
from . import commands


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="print JSON")
    common.add_argument(
        "--timeout", type=float, default=15.0, help="seconds per request (default 15)"
    )
    common.add_argument("--user-agent", help="identify yourself to the site")

    parser = argparse.ArgumentParser(
        prog="wttd", description="Unofficial command line client for wttd.trade."
    )
    parser.add_argument("--version", action="version", version=f"wttd {__version__}")
    subparsers = parser.add_subparsers(required=True, metavar="COMMAND")

    def add(name: str, handler: Any, summary: str) -> argparse.ArgumentParser:
        command: argparse.ArgumentParser = subparsers.add_parser(
            name, parents=[common], help=summary, description=summary
        )
        command.set_defaults(handler=handler)
        return command

    add("search", commands.search, "search items").add_argument("query")
    add("item", commands.item, "show one item by its exact name").add_argument("name")

    top = add("top", commands.top, "five most expensive items")
    top.add_argument("--by", choices=[c.value for c in Currency], default="medals")

    worth = add("worth", commands.worth, "items priced around another item")
    worth.add_argument("name")
    side = worth.add_mutually_exclusive_group(required=True)
    side.add_argument("--at-most", action="store_true", help="same price or cheaper")
    side.add_argument("--at-least", action="store_true", help="same price or dearer")

    history = add("history", commands.history, "price history of an item")
    history.add_argument("name")
    history.add_argument(
        "--range", choices=[r.value for r in TimeRange], default="30days"
    )

    updates = add("updates", commands.updates, "recently repriced items")
    updates.add_argument("-n", "--limit", type=int, default=8, help="1 to 20")

    watch = add(
        "watch", commands.watch, "print price updates as they happen (Ctrl+C stops)"
    )
    watch.add_argument(
        "--interval", type=float, default=120.0, help="seconds between polls"
    )

    trade = add("trade", commands.trade, "evaluate a trade")
    for flag, text in (("--give", "what you give"), ("--receive", "what you get")):
        trade.add_argument(
            flag,
            action="append",
            default=[],
            metavar="NAME[:QTY]",
            help=f"{text}; repeat for several items",
        )
    trade.add_argument("--give-medals", type=int, default=0, metavar="N")
    trade.add_argument("--receive-medals", type=int, default=0, metavar="N")

    auto = add("auto", commands.auto, "answer JSON trade requests from standard input")
    auto.add_argument("--prices", metavar="FILE", help="keep prices in this file")
    auto.add_argument(
        "--memory", metavar="FILE", help="keep cooldowns and losses in this file"
    )
    auto.add_argument("--log", metavar="FILE", help="append the trade log here")
    return parser
