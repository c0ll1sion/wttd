"""Offers for things that are not on the wishlist, and what is never risked."""

import unittest

from wttd import Command, Reason, TradeWindow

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


class Collecting(unittest.TestCase):
    def test_a_new_vehicle_is_looked_for_without_a_wishlist(self):
        table = Table(wishlist={}, collect_vehicles=True)
        players = {"Ann": {"Jet": 1, "Rifle": 1}, "Bob": {"Wreck": 1}}
        step = table.bot.choose(players, {**INVENTORY, "Tank": 4})
        self.assertEqual((step.player, step.targets), ("Bob", ("Wreck",)))
        step = table.bot.open("Bob", {**INVENTORY, "Tank": 4}, step.targets)
        self.assertIs(step.command, Command.PLACE)
        ready = table.settle(step.give, {"Wreck": 1})
        self.assertIs(ready.command, Command.READY)
        self.assertTrue(
            table.bot.confirm(ready.revision, TradeWindow(step.give, {"Wreck": 1}))
        )

    def test_the_wishlist_goes_first(self):
        table = Table(wishlist={"Rifle": 1}, collect_vehicles=True)
        table.site.items["rifle"]["community_price"] = "260"
        players = {"Ann": {"Rifle": 1}, "Bob": {"F-35G": 1}}
        self.assertEqual(table.bot.choose(players, INVENTORY).targets, ("Rifle",))

    def test_the_last_copy_is_never_given(self):
        for name in ("F-35I", "F-35G", "Wreck"):
            table = Table(wishlist={}, collect_vehicles=True, protect_top=0)
            table.bot.open("Ann", INVENTORY)
            step = table.settle({}, {name: 1})
            offers = [step.give] if step.command is Command.PLACE else []
            while (step := table.bot.another_offer()).command is Command.PLACE:
                offers.append(step.give)
            for offer in offers:
                for item, count in offer.items():
                    self.assertLess(count, INVENTORY[item], offer)

    def test_the_last_copy_is_refused_even_if_you_put_it_in(self):
        table = Table(wishlist={}, collect_vehicles=True)
        table.bot.open("Ann", {**INVENTORY, "Tank": 4})
        offer = table.settle({}, {"Wreck": 1}).give
        table.settle(offer, {"Wreck": 1})
        step = table.settle({"Truck": 3}, {"Wreck": 1})
        self.assertEqual((step.command, step.reason), ("wait", "user_offer"))

    def test_the_sections_are_chosen_separately(self):
        for name, setting in (
            ("Rifle", "collect_weapons"),
            ("Wreck", "collect_vehicles"),
        ):
            for chosen in ("collect_weapons", "collect_vehicles"):
                with self.subTest(name=name, chosen=chosen):
                    table = Table(wishlist={}, **{chosen: True})
                    table.site.items["rifle"]["community_price"] = "260"
                    step = table.bot.choose({"Bob": {name: 1}}, INVENTORY)
                    found = step.command is Command.REQUEST
                    self.assertEqual(found, chosen == setting)

    def test_only_new_items_count(self):
        table = Table(collect_vehicles=True)
        table.bot.open("Ann", INVENTORY)
        for name in ("Jet", "Rifle", "Dragon Skin", "Scrap"):
            with self.subTest(name=name):
                step = table.settle({}, {name: 1})
                self.assertIs(step.reason, Reason.WAITING_FOR_ITEM)

    def test_it_is_off_by_default(self):
        table = Table()
        table.bot.open("Ann", INVENTORY)
        step = table.settle({}, {"F-35I": 1})
        self.assertIs(step.reason, Reason.WAITING_FOR_ITEM)


class Extras(unittest.TestCase):
    def start(self, inventory=INVENTORY, **settings):
        table = Table(**{"pay_for_extras": True, **settings})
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

    def test_a_bonus_is_not_paid_for_by_default(self):
        table = Table()
        offer = dict(table.bot.open("Bob", INVENTORY, "F-35G").give)
        table.settle(offer, {})
        both = {"F-35G": 1, "Jet": 1}
        self.assertIs(table.settle(offer, both).command, Command.READY)
        for _ in range(4):
            step = later(table, offer, both)
            self.assertIs(step.reason, Reason.AWAITING_PARTNER)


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
