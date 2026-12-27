"""An offline stand-in for the website, so that no test touches the network."""

from datetime import UTC, datetime, timedelta

from wttd import BotSettings, PriceBook, TradeBot, TradeRules, TradeWindow, WttdClient
from wttd.exceptions import TransportError


def item(name, value, demand=5.0, kind="vehicles", rarity="Rare"):
    return {
        "id": f"{kind}-{name}",
        "name": name,
        "description": "",
        "type": kind,
        "rarity": rarity,
        "community_price": str(value),
        "robux_price": None,
        "demand": demand,
        "year": None,
        "limited": False,
        "animated": False,
        "bullet_VFX": False,
    }


def skin(name, value, demand=3.0, rarity="Rare"):
    return item(name, value, demand, "skins", rarity)


PLAIN = {"use_demand": False, "split_penalty_percent": 0}
CATALOGUE = [
    item("F-35G", 5000, 5.4),
    item("F-35I", 9000),
    item("Abrams", 3000),
    item("Jet", 2000),
    item("Heli", 1500),
    item("Tank", 1000),
    item("Truck", 500),
    item("Boat", 300),
    item("Buggy", 100),
    item("Wreck", 900, 1.0),
    item("Scrap", 30, 0.5),
    item("Rifle", 200, 4.0, "weapons"),
    item("Ghost", "Untradable"),
    skin("Dragon Skin", 800, 4.0, "Legendary"),
    skin("Gold Skin", 400),
    skin("Paint Skin", 140),
    skin("Flag Skin", 60, rarity="Common"),
    skin("Mud Skin", 10, 1.0, "Common"),
    skin("Myth Skin", 20, 1.0, "Mythic"),
    skin("Liked Skin", 40, 7.0, "Limited"),
]


class Site:
    def __init__(self, items=CATALOGUE):
        self.items = {entry["name"].casefold(): dict(entry) for entry in items}
        self.history = {}
        self.down = False
        self.requests = 0

    def get_json(self, path, params):
        self.requests += 1
        if self.down:
            raise TransportError("the site is down")
        if path == "/api/search":
            query = params["q"].strip().casefold()
            if query.startswith("@"):
                return self.cheaper(query[1:].rsplit(" ", 1)[0])
            hits = [v for k, v in self.items.items() if query in k]
            hits.sort(key=lambda v: v["name"].casefold() != query)
            return hits[:10]
        if path == "/api/top-items":
            return self.by_price()[:5]
        points = self.history.get(params["itemId"], [])
        now = datetime.now(UTC)
        return {
            "data": [
                {"date": (now - timedelta(days=days)).isoformat(), "price": price}
                for days, price in points
            ]
        }

    def by_price(self):
        priced = [
            entry
            for entry in self.items.values()
            if entry["community_price"].replace(".", "").isdigit()
        ]
        return sorted(priced, key=lambda entry: -float(entry["community_price"]))

    def cheaper(self, name):
        most = float(self.items[name]["community_price"])
        return [e for e in self.by_price() if float(e["community_price"]) <= most][:20]

    def client(self):
        client = WttdClient(min_interval=0, cache=False)
        client._transport.get_json = self.get_json
        return client


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class Table:
    """A trade bot together with everything a test needs to drive it."""

    def __init__(self, wishlist=None, rules=None, **settings):
        self.site = Site()
        self.clock = Clock()
        self.records = []
        self.prices = PriceBook(self.site.client(), clock=self.clock)
        rules = TradeRules(
            wishlist={"F-35G": 1} if wishlist is None else wishlist, **(rules or {})
        )
        self.settings = BotSettings(rules=rules, **settings)
        self.bot = TradeBot(
            self.prices, self.settings, log=self.records.append, clock=self.clock
        )

    def value(self, offer):
        return sum(
            float(self.site.items[name.casefold()]["community_price"]) * count
            for name, count in offer.items()
        )

    def settle(self, give, receive, **medals):
        """Show the window, let it stay quiet, and return the step that follows."""
        window = TradeWindow(give, receive, **medals)
        self.bot.update(window)
        self.clock.advance(self.settings.settle_time + 0.1)
        return self.bot.update(window)
