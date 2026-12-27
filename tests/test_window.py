"""Changing your side by hand, other offers, and what the window is worth."""

import unittest

from wttd import Command, JsonApi, Reason, TradeWindow

from .fakes import Site, Table

INVENTORY = {
    "Abrams": 1,
    "Jet": 2,
    "Heli": 1,
    "Tank": 2,
    "Truck": 3,
    "Boat": 3,
    "Buggy": 5,
}
WISHED = {"F-35G": 1}


def placed(**settings):
    table = Table(**settings)
    offer = dict(table.bot.open("Bob", INVENTORY, "F-35G").give)
    table.settle(offer, {})
    return table, offer


class ByHand(unittest.TestCase):
    def test_a_good_change_stays_and_is_confirmed(self):
        table, _ = placed()
        mine = {"Abrams": 1, "Tank": 1}
        step = table.settle(mine, WISHED)
        self.assertEqual((step.command, step.decision.trade.profit), ("ready", 1000))
        self.assertTrue(table.bot.confirm(step.revision, TradeWindow(mine, WISHED)))

    def test_a_bad_change_stays_and_is_never_confirmed(self):
        table, _ = placed()
        mine = {"Abrams": 1, "Jet": 2}
        step = table.settle(mine, WISHED)
        self.assertEqual((step.command, step.reason), ("wait", "user_offer"))
        self.assertEqual(step.decision.trade.profit, -2000)
        self.assertFalse(table.bot.confirm(step.revision, TradeWindow(mine, WISHED)))
        table.clock.advance(91)
        step = table.bot.update(TradeWindow(mine, WISHED))
        self.assertEqual((step.command, step.reason), ("decline", "timeout"))

    def test_an_emptied_side_is_left_alone(self):
        table, _ = placed()
        step = table.settle({}, WISHED)
        self.assertEqual((step.command, step.reason), ("wait", "user_offer"))

    def test_another_offer_takes_over_again(self):
        table, offer = placed()
        table.settle({"Abrams": 1}, WISHED)
        step = table.bot.another_offer()
        self.assertIs(step.command, Command.PLACE)
        self.assertNotEqual(step.give, offer)
        self.assertIs(table.settle(step.give, WISHED).command, Command.READY)

    def test_putting_the_offer_back_ends_it(self):
        table, offer = placed()
        table.settle({"Abrams": 1}, {})
        step = table.settle(offer, WISHED)
        self.assertIs(step.command, Command.READY)


class OtherOffers(unittest.TestCase):
    def test_the_profit_is_known_at_once(self):
        table, _ = placed()
        step = table.bot.another_offer()
        self.assertEqual(step.decision.trade.given, table.value(step.give))
        self.assertGreaterEqual(step.decision.trade.profit, 0)

    def test_one_of_the_listed_offers_can_be_taken(self):
        table, offer = placed()
        listed = table.bot.offers()
        self.assertEqual((listed.command, len(listed.options)), ("wait", 3))
        gives = [dict(option.give) for option in listed.options]
        self.assertNotIn(offer, gives)
        self.assertEqual(len({tuple(sorted(g.items())) for g in gives}), 3)
        step = table.bot.another_offer(2)
        self.assertEqual((step.command, step.give), ("place", gives[2]))
        self.assertIs(table.settle(step.give, WISHED).command, Command.READY)

    def test_a_list_does_not_outlive_the_window(self):
        table, offer = placed()
        table.bot.offers()
        table.settle(offer, {"Buggy": 1})
        self.assertIs(table.bot.another_offer(0).reason, Reason.OUTDATED)
        self.assertIs(table.bot.another_offer(99).reason, Reason.OUTDATED)

    def test_listing_changes_nothing(self):
        table, offer = placed()
        ready = table.settle(offer, WISHED)
        table.bot.offers()
        self.assertTrue(table.bot.confirm(ready.revision, TradeWindow(offer, WISHED)))


class View(unittest.TestCase):
    def test_every_step_shows_both_sides(self):
        table, offer = placed()
        steps = [table.bot.update(TradeWindow(offer, {**WISHED, "Buggy": 2}))]
        table.clock.advance(3)
        steps.append(table.bot.update(TradeWindow(offer, {**WISHED, "Buggy": 2})))
        steps += [table.bot.offers(), table.bot.another_offer()]
        for step in steps:
            with self.subTest(reason=step.reason):
                line = step.view.receive[1]
                self.assertEqual(
                    (line.name, line.quantity, line.value, line.demand, line.total),
                    ("Buggy", 2, 100, 5, 200),
                )
                self.assertEqual(len(step.view.give), len(offer))
                self.assertEqual(
                    step.view.trade.profit, 5200 - table.value(offer), step.reason
                )

    def test_a_change_never_shows_the_old_profit(self):
        table, offer = placed()
        self.assertGreater(table.settle(offer, WISHED).decision.trade.profit, 0)
        step = table.bot.update(TradeWindow(offer, {"Buggy": 1}))
        self.assertIsNone(step.decision)
        self.assertEqual(step.view.trade.profit, 100 - table.value(offer))

    def test_an_unknown_price_leaves_the_total_open(self):
        table, offer = placed()
        view = table.settle(offer, {"Ghost": 1, "Nothing": 1}).view
        self.assertEqual([line.total for line in view.receive], [None, None])
        self.assertIsNone(view.trade)

    def test_medals_count(self):
        table, offer = placed()
        view = table.settle(offer, WISHED, receive_medals=100).view
        self.assertEqual(view.trade.received, 5090)


class Json(unittest.TestCase):
    def test_a_window_button(self):
        api = JsonApi(Site().client(), log=lambda record: None)
        settings = {"wishlist": {"F-35G": 1, "Heli": 1}}
        api.handle({"op": "settings", "settings": settings})
        inventory = {"Jet": 3, "Tank": 3, "Truck": 3}
        targets = ["F-35G", "Heli"]
        request = {"player": "Bob", "inventory": inventory, "target": targets}
        step = api.handle({"op": "open", **request})["result"]
        self.assertEqual(step["targets"], targets)
        listed = api.handle({"op": "offers"})["result"]
        chosen = api.handle({"op": "another_offer", "option": 1})["result"]
        self.assertEqual(chosen["give"], listed["options"][1]["give"])
        self.assertEqual(chosen["view"]["give"], [])
        for wrong in ([], 5, ["F-35G"] * 13):
            answer = api.handle({"op": "open", **request, "target": wrong})
            self.assertFalse(answer["ok"])


if __name__ == "__main__":
    unittest.main()
