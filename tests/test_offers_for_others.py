"""Offers for things that are not on the wishlist, and what is never risked."""

import unittest

from wttd import BotSettings, Command, Reason, TradeWindow

from .fakes import Table

INVENTORY = {
    "Abrams": 1,
    "Jet": 2,
    "Heli": 1,
    "Tank": 2,
    "Truck": 3,
    "Boat": 3,
    "Buggy": 5,
}


def later(table, give, receive, seconds=25):
    table.clock.advance(seconds)
    return table.bot.update(TradeWindow(give, receive))


class NewVehicles(unittest.TestCase):
    def setUp(self):
        self.table = Table(collect_vehicles=True)
        self.table.bot.open("Ann", INVENTORY)

    def test_an_offer_is_placed_but_ready_is_never_pressed(self):
        step = self.table.settle({}, {"F-35I": 1})
        self.assertIs(step.command, Command.PLACE)
        offer = dict(step.give)
        self.assertLessEqual(self.table.value(offer), 9000)
        window = TradeWindow(offer, {"F-35I": 1})
        step = self.table.settle(offer, {"F-35I": 1})
        self.assertEqual((step.command, step.reason), ("wait", "user_ready"))
        self.assertFalse(self.table.bot.confirm(step.revision, window))
        for _ in range(10):
            step = later(self.table, offer, {"F-35I": 1}, 61)
            self.assertEqual((step.command, step.reason), ("wait", "user_ready"))

    def test_other_offers_never_repeat_and_never_lose(self):
        seen = [dict(self.table.settle({}, {"F-35I": 1}).give)]
        for _ in range(12):
            step = self.table.bot.another_offer()
            self.assertIs(step.command, Command.PLACE)
            self.assertNotIn(step.give, seen)
            self.assertLessEqual(self.table.value(step.give), 9000)
            seen.append(dict(step.give))
        step = self.table.settle(seen[-1], {"F-35I": 1})
        self.assertIs(step.reason, Reason.USER_READY)

    def test_the_last_offer_stays_when_there_is_no_other(self):
        table = Table()
        mine = {"Abrams": 1, "Heli": 1}
        table.bot.open("Bob", mine, "F-35G")
        step = table.bot.another_offer()
        self.assertEqual((step.command, step.reason), ("wait", "no_more_offers"))
        table.settle(mine, {})
        step = table.settle(mine, {"F-35G": 1})
        self.assertIs(step.command, Command.READY)

    def test_only_new_vehicles_count(self):
        for name in ("Jet", "Rifle", "Dragon Skin", "Scrap"):
            with self.subTest(name=name):
                step = self.table.settle({}, {name: 1})
                self.assertIs(step.reason, Reason.WAITING_FOR_ITEM)

    def test_it_is_off_by_default(self):
        table = Table()
        table.bot.open("Ann", INVENTORY)
        step = table.settle({}, {"F-35I": 1})
        self.assertIs(step.reason, Reason.WAITING_FOR_ITEM)

    def test_it_needs_the_bot_to_place_items(self):
        with self.assertRaises(ValueError):
            BotSettings(collect_vehicles=True, auto_incoming=False)


class Extras(unittest.TestCase):
    def start(self, inventory=INVENTORY, **settings):
        table = Table(**settings)
        offer = dict(table.bot.open("Bob", inventory, "F-35G").give)
        table.settle(offer, {})
        return table, offer

    def test_something_else_gets_an_offer_of_its_own(self):
        table, offer = self.start()
        table.settle(offer, {"F-35I": 1})
        step = later(table, offer, {"F-35I": 1})
        self.assertIs(step.command, Command.PLACE)
        self.assertGreater(table.value(step.give), table.value(offer))
        self.assertLessEqual(table.value(step.give) * 1.1, 9000)
        offer = dict(step.give)
        self.assertIs(table.settle(offer, {"F-35I": 1}).command, Command.READY)

    def test_an_extra_is_paid_on_top_and_taken_back_with_it(self):
        inventory = {**INVENTORY, "Tank": 6}
        table, offer = self.start(inventory, protect_top=1)
        both = {"F-35G": 1, "Jet": 1}
        table.settle(offer, both)
        step = later(table, offer, both)
        self.assertIs(step.command, Command.PLACE)
        more = dict(step.give)
        added = table.value(more) - table.value(offer)
        self.assertGreater(added, 0)
        self.assertLessEqual(added * 1.1, 2000)
        self.assertIs(table.settle(more, both).command, Command.READY)
        step = table.settle(more, {"F-35G": 1})
        self.assertEqual((step.command, step.give), (Command.PLACE, offer))

    def test_a_patient_player_changes_nothing(self):
        table, offer = self.start()
        step = table.settle(offer, {"F-35G": 1, "F-35I": 1})
        self.assertIs(step.command, Command.READY)
        step = later(table, offer, {"F-35G": 1, "F-35I": 1}, 5)
        self.assertIs(step.reason, Reason.AWAITING_PARTNER)

    def test_it_can_be_turned_off(self):
        table, offer = self.start(pay_for_extras=False)
        table.settle(offer, {"F-35I": 1})
        step = later(table, offer, {"F-35I": 1})
        self.assertIsNot(step.command, Command.PLACE)


class Leaders(unittest.TestCase):
    def test_the_best_vehicles_are_only_for_wishes(self):
        table = Table(just_profit=True)
        table.bot.open("Ann", INVENTORY)
        step = table.settle({}, {"F-35I": 1})
        self.assertIs(step.command, Command.PLACE)
        self.assertNotIn("Abrams", step.give)
        self.assertNotIn("Heli", step.give)
        self.assertLessEqual(step.give.get("Jet", 0), 1)
        wished = Table().bot.open("Bob", {"Abrams": 1, "Heli": 1}, "F-35G")
        self.assertEqual(wished.give, {"Abrams": 1, "Heli": 1})

    def test_a_wish_does_not_unlock_them_for_the_rest(self):
        table = Table(just_profit=True, wishlist={"Truck": 1})
        inventory = {"Abrams": 1, "Heli": 1, "Tank": 1, "Boat": 3, "Buggy": 5}
        table.bot.open("Ann", inventory)
        step = table.settle({}, {"F-35I": 1, "Truck": 1})
        self.assertFalse(step.give.keys() & {"Abrams", "Heli", "Tank"}, step.give)

    def test_a_gift_is_not_answered_with_one(self):
        table = Table()
        table.bot.open("Ann", {"Buggy": 1})
        step = table.settle({}, {"F-35I": 1})
        self.assertNotIn("Buggy", step.give)


class Fixes(unittest.TestCase):
    def test_an_outage_at_confirm_is_judged_again(self):
        table = Table()
        offer = dict(table.bot.open("Bob", INVENTORY, "F-35G").give)
        table.settle(offer, {})
        step = table.settle(offer, {"F-35G": 1})
        window = TradeWindow(offer, {"F-35G": 1})
        table.clock.advance(61)
        table.prices._histories.clear()
        find = table.prices.find

        def fail(*args):
            table.site.down = True
            try:
                return find("Unheard of", 0)
            finally:
                table.site.down = False

        table.prices.find = fail
        self.assertFalse(table.bot.confirm(step.revision, window))
        table.prices.find = find
        self.assertIs(table.bot.update(window).command, Command.READY)

    def test_a_freebie_does_not_stop_a_sale(self):
        table = Table(rules={"sell": ["Jet"]})
        table.bot.open("Ann", INVENTORY)
        step = table.settle({}, {"Flag Skin": 1}, receive_medals=2600)
        self.assertEqual(step.give, {"Jet": 1})

    def test_wishes_by_id(self):
        table = Table(wishlist={"vehicles-F-35G": 1})
        self.assertIs(
            table.bot.choose({"Bob": {"F-35G": 1}}, INVENTORY).command, Command.REQUEST
        )
        table = Table(wishlist={"vehicles-F-35G": 1})
        table.bot.open("Bob", INVENTORY)
        self.assertIs(table.settle({}, {"F-35G": 1}).command, Command.PLACE)


if __name__ == "__main__":
    unittest.main()
