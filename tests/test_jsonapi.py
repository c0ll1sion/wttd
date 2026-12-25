"""A whole session through JSON, as a server in another language would run it."""

import json
import tempfile
import unittest
from pathlib import Path

from wttd import JsonApi, PriceBook

from .fakes import Clock, Site


class Api(unittest.TestCase):
    def setUp(self):
        self.site = Site()
        self.api = JsonApi(self.site.client(), log=lambda record: None)

    def ask(self, **request):
        answer = self.api.handle(json.loads(json.dumps(request)))
        return json.loads(json.dumps(answer))

    def test_session(self):
        settings = {"wishlist": {"F-35G": {"quantity": 1}}, "settle_time": 0}
        self.assertEqual(self.ask(op="settings", settings=settings), {"ok": True})
        inventory = {"Abrams": 1, "Jet": 1}
        step = self.ask(op="choose", players={"Bob": {"F-35G": 1}}, inventory=inventory)
        self.assertEqual((step["command"], step["player"]), ("request", "Bob"))
        step = self.ask(op="open", player="Bob", target="F-35G", inventory=inventory)
        self.assertEqual(step["command"], "place")
        trade, offer = step["trade"], step["give"]
        self.ask(op="update", give=offer, receive=[])
        step = self.ask(op="update", give=offer, receive={"F-35G": 1}, trade=trade)
        self.assertEqual(step["command"], "ready")
        self.assertEqual(step["verdict"]["action"], "accept")
        confirm = {"op": "confirm", "trade": trade, "revision": step["revision"]}
        self.assertEqual(
            self.ask(**confirm, give=offer, receive={"F-35G": 1}), {"confirmed": True}
        )
        self.assertEqual(
            self.ask(**confirm, give=offer, receive={"Buggy": 1}), {"confirmed": False}
        )
        self.assertEqual(
            self.ask(op="finish", trade=trade, inventory={"F-35G": 1}),
            {"wishlist": {}},
        )

    def test_prices_can_be_loaded_ahead(self):
        answer = self.ask(op="load", names=["Jet", "No such thing"])
        self.assertEqual(answer, {"unknown": ["No such thing"]})
        asked = self.site.requests
        self.ask(give={"Jet": 1}, receive={"Jet": 1})
        self.assertEqual(self.site.requests, asked)

    def test_answers_about_another_trade_are_ignored(self):
        self.ask(op="open", player="Bob", inventory={})
        answer = self.ask(op="close", trade="someone-else")
        self.assertEqual(answer["reason"], "outdated")
        self.assertEqual(self.ask(op="update", give={}, receive={})["command"], "wait")

    def test_stateless_requests(self):
        answer = self.ask(inventory={"Jet": 1}, receive={"Jet": 1})
        self.assertEqual(answer["reason"], "no_offer")
        answer = self.ask(give={"Buggy": 1}, receive={"Jet": 1})
        self.assertEqual(answer["action"], "accept")

    def test_bad_requests_approve_nothing(self):
        for request in (
            [],
            {"op": "nope"},
            {"op": "update", "give": {}},
            {"give": {}, "receive": {}, "giv": 1},
            {"give": {}, "receive": {}, "settings": {"min_proft_percent": 5}},
            {"give": {}, "receive": {}, "settings": {"test_mode": "false"}},
            {"give": {"Jet": 0.5}, "receive": {}},
            {"op": "update", "give": {"Jet": 0}, "receive": {}},
            {"op": "review", "trade": None, "revision": 1, "accept": "yes"},
        ):
            with self.subTest(request=request):
                answer = self.api.handle(request)
                self.assertEqual(
                    (answer["action"], answer["command"]), ("error", "wait")
                )


class Prices(unittest.TestCase):
    def test_cached_saved_and_aged(self):
        site, clock = Site(), Clock()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "prices.json"
            prices = PriceBook(site.client(), path, clock=clock)
            prices.find("Jet", max_age=3600)
            asked = site.requests
            prices.find("jet", max_age=3600)
            self.assertEqual(site.requests, asked, "asked again within max_age")

            clock.advance(100)
            again = PriceBook(site.client(), path, clock=clock)
            item = again.find("Jet", max_age=3600)
            self.assertEqual(site.requests, asked, "the file was not used")

            clock.advance(4000)
            site.down = True
            item = again.find("Jet", max_age=3600)
            self.assertTrue(again.is_stale(item, max_age=3600))


if __name__ == "__main__":
    unittest.main()
