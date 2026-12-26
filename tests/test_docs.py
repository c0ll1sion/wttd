"""Runs every example of the README, ``docs`` and the docstrings, offline."""

import contextlib
import importlib
import inspect
import io
import itertools
import json
import os
import pkgutil
import re
import shlex
import tempfile
import textwrap
import unittest
import uuid
from dataclasses import MISSING, fields
from pathlib import Path
from unittest import mock

import wttd
from wttd import ApiError, BotSettings, Command, JsonApi, Reason, TradeRules, WttdClient
from wttd.cli import main

from .fakes import item

ROOT = Path(__file__).parents[1]
PAGES = [ROOT / "README.md", *sorted((ROOT / "docs").rglob("*.md"))]
FENCE = re.compile(r"^```(\w+)\n(.*?)^```$", re.MULTILINE | re.DOTALL)
LINK = re.compile(r"\]\((?!https?://)([^)#]*)(?:#([^)]*))?\)")
TRADE_ID = uuid.UUID("9f1c2a7b" + "0" * 24)


def entry(name, price, demand, kind, rarity, number, robux):
    return {
        **item(name, price, demand, kind, rarity),
        "id": f"{kind}-{number}",
        "robux_price": robux,
    }


CATALOGUE = [
    entry("Independence X", "17.3k", 9.0, "vehicles", "Mythic", 328, 2499),
    entry("F-117N Seahawk", "16.0k", 7.3, "vehicles", "Mythic", 285, 1299),
    entry("BMD-4M", "15.5k", 6.1, "vehicles", "Mythic", 326, 1299),
    entry("AH-64 Apache Longbow", "13.2k", 7.9, "vehicles", "Mythic", 310, 1299),
    entry("TOS-01 Buratino", "11.2k", 7.4, "vehicles", "Mythic", 297, 1299),
    entry("TO-55", "5.3k", 3.3, "vehicles", "Mythic", 355, 1499),
    entry("F-35G Lightning II", "5.1k", 5.4, "vehicles", "Legendary", 362, 999),
    entry("Ekranoplan", "3.9k", 3.7, "vehicles", "Mythic", 365, 1499),
    entry("B-1R Regional", "3.4k", 6.1, "vehicles", "Mythic", 360, 1199),
    entry("Leopard 2A-RC", "700", 4.6, "vehicles", "Legendary", 346, 699),
    entry("LAV-AD", "374", 5.1, "vehicles", "Legendary", 307, None),
    entry("Bob Semple", "197", 2.9, "vehicles", "Legendary", 364, 199),
    entry("Ice Lake", "72", 4.1, "skins", "Limited", 273, 0),
    entry("Doppler", "58", 5.5, "skins", "Limited", 280, None),
    entry("BTR-80", "50", 4.8, "vehicles", "Rare", 321, None),
    entry("Phantom Drift", "41", 3.1, "skins", "Limited", 281, None),
    entry("Gold Rush", "39", 7.4, "skins", "Limited", 305, None),
    entry("Gold Ore", "34", 1.9, "skins", "Epic", 199, 0),
    entry("Money", "20", 1.8, "skins", "Epic", 201, 0),
    entry("Black Gold", "3", 0.7, "skins", "Legendary", 243, 0),
]
HISTORY = [
    ("2026-12-19T10:00:00+00:00", 5100),
    ("2026-12-21T08:30:00+00:00", 5200),
    ("2026-12-23T12:00:00+00:00", 5100),
]


class Website:
    def __init__(self):
        self.polls = 0
        self.items = CATALOGUE

    def __call__(self, path, params):
        if path == "/api/search":
            return self.search(params["q"].strip().casefold())
        if path == "/api/top-items":
            return self.items[:5]
        if "itemId" in params:
            return {"data": [{"date": at, "price": price} for at, price in HISTORY]}
        return self.updates()[: int(params["limit"])]

    def search(self, query):
        if not query.startswith("@"):
            hits = [i for i in self.items if query in i["name"].casefold()]
            return sorted(hits, key=lambda i: i["name"].casefold() != query)[:10]
        name, operator = query[1:].rsplit(" ", 1)
        names = [i["name"].casefold() for i in self.items]
        if name not in names:
            raise ApiError(404, "item not found")
        index = names.index(name)
        return self.items[index:] if operator == ">" else self.items[index::-1]

    def updates(self):
        self.polls += 1
        rows = [("BTR-80", 50, 49), ("Bob Semple", 196, 197)]
        if self.polls > 1:
            rows.insert(0, ("Ice Lake", 72, 74))
        return [
            {
                "id": name,
                "name": name,
                "history": [
                    {"date": "2026-12-25T10:00:00+00:00", "price": before},
                    {"date": "2026-12-26T10:00:00+00:00", "price": after},
                ],
            }
            for name, before, after in rows
        ]


@contextlib.contextmanager
def offline():
    website = Website()
    output = io.StringIO()
    before = os.getcwd()
    with (
        tempfile.TemporaryDirectory() as folder,
        mock.patch(
            "wttd.network.transport.Transport.get_json",
            lambda self, path, params: website(path, params),
        ),
        mock.patch("time.sleep", side_effect=[None] * 3 + [KeyboardInterrupt]),
        mock.patch("uuid.uuid4", return_value=TRADE_ID),
        contextlib.redirect_stdout(output),
        contextlib.suppress(KeyboardInterrupt),
    ):
        os.chdir(folder)
        try:
            yield output
        finally:
            os.chdir(before)


def run_python(code):
    with offline() as output:
        exec(compile(code, "example", "exec"), {"__name__": "__main__"})
    return output.getvalue()


def run_command(block):
    """Run the command after ``$`` and return the block as it should look."""
    command = re.match(r"\$ (?:.*\\\n)*.*\n", block)[0]
    words = shlex.split(command[2:].replace("\\\n", " "))
    with offline() as output:
        main(words[1:])
    return command + output.getvalue()


def run_session(requests):
    """Answer the requests of one page as one ``wttd auto`` session."""
    with offline(), WttdClient() as client:
        api = JsonApi(client, log=lambda record: None)
        return [json.loads(json.dumps(api.handle(entry))) for entry in requests]


def shorten(answer, shown):
    """Keep only the fields of an answer that the page shows."""
    if not isinstance(answer, dict) or not isinstance(shown, dict):
        return answer
    return {key: shorten(answer.get(key), shown[key]) for key in shown}


def blocks(page):
    return FENCE.findall(page.read_text(encoding="utf-8"))


def anchors(page):
    text = re.sub(FENCE, "", page.read_text(encoding="utf-8"))
    titles = re.findall(r"^#+ (.+)$", text, re.MULTILINE)
    return {
        re.sub(r"[^\w\- ]", "", title.lower()).strip().replace(" ", "-")
        for title in titles
    }


class Examples(unittest.TestCase):
    maxDiff = None

    def test_python(self):
        for page in PAGES:
            found = [*blocks(page), ("", "")]
            for (kind, code), (after, expected) in itertools.pairwise(found):
                if kind != "python":
                    continue
                with self.subTest(page=page.name, code=code):
                    printed = run_python(code)
                    self.assertEqual(printed, expected if after == "text" else "")

    def test_console(self):
        for page in PAGES:
            for kind, block in blocks(page):
                if kind == "console":
                    with self.subTest(page=page.name, block=block):
                        self.assertEqual(run_command(block), block)

    def test_json_session(self):
        found = [json.loads(b) for k, b in blocks(ROOT / "docs/json.md") if k == "json"]
        requests, answers = found[::2], found[1::2]
        for answer, shown in zip(run_session(requests), answers, strict=True):
            with self.subTest(shown=shown):
                self.assertEqual(shorten(answer, shown), shown)

    def test_docstrings(self):
        objects = {}
        for module in pkgutil.walk_packages(wttd.__path__, "wttd."):
            if module.name.endswith("__main__"):
                continue
            for _, value in inspect.getmembers(importlib.import_module(module.name)):
                if getattr(value, "__module__", "").startswith("wttd"):
                    objects[id(value)] = value
                    if inspect.isclass(value):
                        objects.update((id(v), v) for v in vars(value).values())
        ran = 0
        for value in objects.values():
            doc = inspect.getdoc(value) or ""
            _, found, code = doc.partition(".. code-block:: python\n")
            if found and callable(value):
                name = getattr(value, "__qualname__", value)
                code = re.split(r"\n(?=\S)", code)[0]
                with self.subTest(name=name):
                    run_python(textwrap.dedent(code))
                    ran += 1
        self.assertGreater(ran, 30)


class Coverage(unittest.TestCase):
    def test_links_lead_somewhere(self):
        for page in PAGES:
            text = re.sub(FENCE, "", page.read_text(encoding="utf-8"))
            for target, anchor in LINK.findall(text):
                with self.subTest(page=page.name, target=target, anchor=anchor):
                    goal = (page.parent / target).resolve() if target else page
                    self.assertTrue(goal.is_file())
                    if anchor:
                        self.assertIn(anchor, anchors(goal))

    def test_every_setting_has_its_default(self):
        text = (ROOT / "docs/settings.md").read_text(encoding="utf-8")
        rows = dict(re.findall(r"^\| `(\w+)` \| `([^`]*)` \|", text, re.MULTILINE))
        expected = {}
        for field in (*fields(TradeRules), *fields(BotSettings)):
            if field.name == "rules":
                continue
            default = field.default
            if default is MISSING:
                default = field.default_factory()
            if isinstance(default, frozenset | tuple):
                default = []
            if isinstance(default, float) and default.is_integer():
                default = int(default)
            expected[field.name] = repr(default)
        self.assertEqual(rows, expected)

    def test_every_reason_and_command_is_listed(self):
        text = (ROOT / "docs/types.md").read_text(encoding="utf-8")
        for value in (*Reason, *Command):
            with self.subTest(value=value):
                self.assertIn(f"| `{value}` |", text)

    def test_every_method_has_a_page(self):
        for folder, owner in (
            ("client", WttdClient),
            ("bot", wttd.TradeBot),
            ("prices", wttd.PriceBook),
        ):
            for name, value in inspect.getmembers(owner, inspect.isfunction):
                if name.startswith("_"):
                    continue
                with self.subTest(method=name):
                    page = ROOT / "docs" / folder / f"{name}.md"
                    text = page.read_text(encoding="utf-8")
                    for parameter in inspect.signature(value).parameters:
                        if parameter != "self":
                            self.assertIn(f"| `{parameter}` |", text)


if __name__ == "__main__":
    unittest.main()
