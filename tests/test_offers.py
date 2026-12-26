"""Which items are picked from the inventory."""

import itertools
import random
import unittest
from unittest import mock

from wttd import Action, Reason, TradeRules

from .fakes import Site, item, skin


class Offers(unittest.TestCase):
    def setUp(self):
        self.client = Site().client()

    def plan(self, inventory, rules=None, **kwargs):
        rules = TradeRules(**(rules or {}))
        goal = {"F-35G": 1}
        return self.client.suggest_offer(inventory, goal, rules=rules, **kwargs)

    def test_the_cheapest_offer_worth_making(self):
        plan = self.plan({"Abrams": 1, "Jet": 1, "Truck": 1, "Boat": 1})
        self.assertEqual(plan.give, {"Abrams": 1, "Jet": 1})
        self.assertEqual(plan.reason, Reason.NO_OFFER if not plan.give else Reason.OK)

    def test_no_skins_while_vehicles_are_enough(self):
        plan = self.plan({"Abrams": 1, "Heli": 1, "Gold Skin": 3, "Dragon Skin": 1})
        self.assertFalse({"Gold Skin", "Dragon Skin"} & set(plan.give), plan.give)

    def test_the_fewest_and_most_valuable_skins_fill_a_gap(self):
        inventory = {"Abrams": 1, "Truck": 1, "Gold Skin": 3, "Dragon Skin": 1}
        plan = self.plan(inventory, rules={"start_profit_percent": 17})
        self.assertEqual(plan.give, {"Abrams": 1, "Truck": 1, "Dragon Skin": 1})

    def test_cheap_skins_are_never_offered_for_a_vehicle(self):
        plan = self.plan({"Abrams": 1, "Truck": 2, "Mud Skin": 9, "Liked Skin": 9})
        self.assertEqual(plan.give, {"Abrams": 1, "Truck": 2})

    def test_a_wanted_skin_is_not_paid_for_with_vehicles(self):
        rules = TradeRules(wishlist={"Dragon Skin": 1})
        plan = self.client.suggest_offer(
            {"Gold Skin": 2, "Truck": 1, "Boat": 1}, {"Dragon Skin": 1}, rules=rules
        )
        self.assertEqual(plan.trade.given, 700)

    def test_a_vehicle_is_not_bought_with_a_pile_of_skins(self):
        plan = self.plan({"Abrams": 1, "Flag Skin": 9, "Gold Skin": 9})
        self.assertEqual(plan.reason, Reason.NO_OFFER)

    def test_duplicates_before_last_copies(self):
        plan = self.plan({"Abrams": 1, "Jet": 1, "Tank": 3, "Truck": 2})
        self.assertNotIn("Jet", plan.give)
        self.assertEqual(plan.give, {"Abrams": 1, "Tank": 1, "Truck": 1})

    def test_reserve_keep_and_wishlist(self):
        inventory = {"Abrams": 2, "Jet": 3, "Tank": 9, "F-35I": 1}
        plan = self.plan(
            inventory,
            rules={
                "reserve": {"Jet": 2},
                "keep": ["F-35I"],
                "wishlist": {"Abrams": 5},
            },
        )
        self.assertFalse({"Abrams", "F-35I"} & set(plan.give))
        self.assertLessEqual(plan.give.get("Jet", 0), 1)

    def test_copies_of_an_item_share_a_cell(self):
        plan = self.plan({"Boat": 30}, rules={"max_offer_items": 20})
        self.assertEqual(plan.give, {"Boat": 15})

    def test_the_number_of_items_is_capped(self):
        self.assertEqual(self.plan({"Boat": 30}).give, {"Boat": 12})

    def test_the_cap_leaves_room_for_valuable_items(self):
        catalogue = [
            item("goal", 14369),
            item("own-a", 500, 2.0),
            item("own-b", 1000, 2.0),
            item("own-c", 100, 7.0),
            item("own-d", 1000, 8.0),
        ]
        client = Site(catalogue).client()
        inventory = {"own-a": 6, "own-b": 4, "own-c": 4, "own-d": 5}
        plan = client.suggest_offer(inventory, {"goal": 1})
        self.assertIs(plan.action, Action.OFFER, plan.reason)
        self.assertLessEqual(sum(plan.give.values()), 12)

    def test_a_side_holds_twelve_different_items(self):
        names = [f"own-{number}x" for number in range(14)]
        catalogue = [item("goal", 5000, 5.4), *(item(name, 300) for name in names)]
        client = Site(catalogue).client()
        plan = client.suggest_offer(dict.fromkeys(names, 1), {"goal": 1})
        self.assertEqual(len(plan.give), 12, plan.give)

    def test_several_copies_are_better_than_all_different(self):
        names = ["Ape", "Bee", "Cow", "Doe"]
        catalogue = [item("goal", 1000, 5), *(item(name, 250) for name in names)]
        client = Site(catalogue).client()
        plan = client.suggest_offer(dict.fromkeys(names, 3), {"goal": 1})
        self.assertEqual(sorted(plan.give.values()), [2, 2], plan.give)

    def pay(self, one, pair, **rules):
        """Offer for 5000, holding one item of ``one`` or two of ``pair``."""
        catalogue = [
            item("goal", 5000, 5),
            item("Base", 3900),
            item("One", one),
            item("Pair", pair),
        ]
        client = Site(catalogue).client()
        inventory = {"Base": 1, "One": 2, "Pair": 3}
        rules = TradeRules(**rules)
        return client.suggest_offer(inventory, {"goal": 1}, rules=rules).give

    def test_copies_may_cost_a_little_more_but_not_much(self):
        cheapest = {"Base": 1, "One": 1}
        rules = {"start_profit_percent": 13}
        self.assertEqual(self.pay(600, 310, **rules), {"Base": 1, "Pair": 2})
        self.assertEqual(self.pay(600, 360, **rules), cheapest)

    def test_copies_are_never_worth_a_loss(self):
        rules = {"start_profit_percent": 0, "min_profit_percent": -5}
        self.assertEqual(self.pay(1100, 575, **rules), {"Base": 1, "One": 1})

    def test_tried_offers_are_not_repeated(self):
        inventory = {"Abrams": 1, "Jet": 2, "Heli": 1, "Tank": 2, "Truck": 4}
        tried = []
        for _ in range(4):
            plan = self.plan(inventory, tried=tried)
            self.assertIs(plan.action, Action.OFFER, plan.reason)
            self.assertNotIn(plan.give, tried)
            self.assertLessEqual(plan.trade.given, 5000)
            tried.append(plan.give)

    def test_a_token_offer_is_not_made(self):
        self.assertEqual(self.plan({"Buggy": 1}).reason, Reason.NO_OFFER)

    def test_agrees_with_trying_every_combination(self):
        chance = random.Random(7)
        found = 0
        for case in range(150):
            catalogue = []
            inventory = {}
            kinds = {}
            for number in range(chance.randint(2, 5)):
                make = chance.choice([item, item, skin])
                name = f"own-{number}x"
                kinds[name] = make
                catalogue.append(
                    make(name, chance.randint(60, 900), chance.randint(2, 9))
                )
                inventory[name] = chance.randint(1, 3)
            catalogue.append(item("goal", chance.randint(500, 2000), 5))
            client = Site(catalogue).client()
            rules = TradeRules(
                min_profit_percent=chance.choice([0, 5, 20]), min_offer_percent=0
            )
            slots = chance.randint(1, 4)

            feasible = []
            counts = [range(n + 1) for n in inventory.values()]
            for combination in itertools.product(*counts):
                give = {k: n for k, n in zip(inventory, combination, strict=True) if n}
                if not 0 < len(give) <= slots:
                    continue
                skins = sum(n for k, n in give.items() if kinds[k] is skin)
                share = 50 if sum(combination) <= 4 else 25
                if skins * 100 > sum(combination) * share:
                    continue
                decision = client.decide_trade(give, {"goal": 1}, rules=rules)
                if decision.action is Action.ACCEPT:
                    feasible.append(give)

            judge = "wttd.trading.judge"
            with mock.patch(f"{judge}.TRADE_SLOTS", slots):
                plan = client.suggest_offer(inventory, {"goal": 1}, rules=rules)
            with self.subTest(case=case):
                if not feasible:
                    self.assertEqual(plan.reason, Reason.NO_OFFER)
                    continue
                found += 1
                self.assertIs(plan.action, Action.OFFER, (plan.reason, feasible[:3]))
                self.assertIn(plan.give, feasible)
        self.assertGreater(found, 50)


if __name__ == "__main__":
    unittest.main()
