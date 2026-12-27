"""A whole session through JSON, as a server in another language would run it."""

import json
import unittest

from wttd import JsonApi

from .fakes import Site


class Api(unittest.TestCase):
    def setUp(self):
        self.site = Site()
        self.api = JsonApi(self.site.client(), log=lambda record: None)

    def ask(self, **request):
        answer = self.api.handle(json.loads(json.dumps(request)))
        answer = json.loads(json.dumps(answer))
        self.assertTrue(answer["ok"], answer)
        return answer["result"]

    def test_session(self):
        settings = {"wishlist": {"F-35G": {"quantity": 1}}, "settle_time": 0}
        table = self.ask(op="settings", settings=settings)
        self.assertEqual(table["wishlist"], {"F-35G": {"quantity": 1, "priority": 0}})
        self.assertEqual((table["settle_time"], table["protect_top"]), (0, 3))
        self.assertEqual(self.ask(op="settings", settings=table), table)
        inventory = {"Abrams": 1, "Jet": 1}
        step = self.ask(op="choose", players={"Bob": {"F-35G": 1}}, inventory=inventory)
        self.assertEqual((step["command"], step["player"]), ("request", "Bob"))
        step = self.ask(op="open", player="Bob", target="F-35G", inventory=inventory)
        self.assertEqual(step["command"], "place")
        trade, offer = step["trade_id"], step["give"]
        self.ask(op="update", give=offer, receive=[])
        step = self.ask(op="update", give=offer, receive={"F-35G": 1}, trade_id=trade)
        self.assertEqual(step["command"], "ready")
        self.assertEqual(step["decision"]["action"], "accept")
        confirm = {"op": "confirm", "trade_id": trade, "revision": step["revision"]}
        self.assertEqual(
            self.ask(**confirm, give=offer, receive={"F-35G": 1}), {"confirmed": True}
        )
        self.assertEqual(
            self.ask(**confirm, give=offer, receive={"Buggy": 1}), {"confirmed": False}
        )
        self.assertEqual(
            self.ask(op="finish", trade_id=trade, inventory={"F-35G": 1}),
            {"wishlist": {}, "session_loss": 0},
        )

    def test_a_trade_you_were_asked_into(self):
        self.ask(op="settings", settings={"settle_time": 0, "auto_incoming": False})
        self.ask(op="open", player="Bob", inventory={"Jet": 1, "Truck": 1})
        step = self.ask(op="update", give=[], receive={"Abrams": 1})
        self.assertEqual(step["command"], "advise")
        self.assertEqual(step["options"][0]["give"], {"Jet": 1, "Truck": 1})

    def test_prices_can_be_loaded_ahead(self):
        answer = self.ask(op="load", names=["Jet", "No such thing"])
        self.assertEqual(answer, {"unknown": ["No such thing"], "done": True})
        asked = self.site.requests
        self.ask(give={"Jet": 1}, receive={"Jet": 1})
        self.assertEqual(self.site.requests, asked)

    def test_answers_about_another_trade_are_ignored(self):
        self.ask(op="open", player="Bob", inventory={})
        answer = self.api.handle({"op": "close", "trade_id": "someone-else"})
        self.assertEqual(answer["error"]["code"], "outdated_trade")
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
            {"op": "review", "trade_id": None, "revision": 1, "accept": "yes"},
        ):
            with self.subTest(request=request):
                answer = self.api.handle(request)
                self.assertFalse(answer["ok"])
                self.assertNotIn("result", answer)
                self.assertEqual(answer["error"]["code"], "invalid_request")

    def test_every_answer_has_the_same_frame(self):
        for request, op in (
            ({"op": "close", "id": 7}, "close"),
            ({"op": "close", "id": 7, "trade_id": "x"}, "close"),
            ({"id": 7, "give": {"Jet": 1}, "receive": {"Jet": 1}}, "decide"),
            ({"op": "nope", "id": 7}, "nope"),
        ):
            with self.subTest(request=request):
                answer = self.api.handle(request)
                last = "result" if answer["ok"] else "error"
                self.assertEqual(list(answer), ["ok", "op", "id", last])
                self.assertEqual((answer["op"], answer["id"]), (op, 7))

    def test_errors_have_codes(self):
        self.site.down = True
        answer = self.api.handle({"give": {"Jet": 1}, "receive": {"Jet": 1}})
        self.assertEqual(answer["error"]["code"], "website_error")
        self.assertEqual(answer["error"]["suggestions"], [])

    def test_session_settings_apply_to_single_trades(self):
        self.ask(op="settings", settings={"keep": ["Jet"]})
        trade = {"give": {"Jet": 1}, "receive": {"F-35G": 1}}
        self.assertEqual(self.ask(**trade)["action"], "decline")
        self.assertEqual(self.ask(**trade, settings={})["action"], "accept")

    def test_another_offer(self):
        self.ask(op="settings", settings={"wishlist": {"F-35G": 1}})
        mine = {"Abrams": 1, "Jet": 2, "Heli": 2, "Tank": 2}
        first = self.ask(op="open", player="Bob", target="F-35G", inventory=mine)
        other = self.ask(op="another_offer", trade_id=first["trade_id"])
        self.assertEqual(other["command"], "place")
        self.assertNotEqual(other["give"], first["give"])


if __name__ == "__main__":
    unittest.main()
