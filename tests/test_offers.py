"""Which items are picked from the inventory."""

import itertools
import random
import unittest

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
        self.assertEqual(plan.give, {"Abrams": 1, "Jet": 1})  # 5000, not above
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
        rules = TradeRules(wishlist={"Dragon Skin": 1}, use_demand=False)
        plan = self.client.suggest_offer(
            {"Gold Skin": 2, "Truck": 1, "Boat": 1}, {"Dragon Skin": 1}, rules=rules
        )
        # The cheapest that pays, not the 800 in vehicles that avoids skins.
        self.assertEqual(plan.trade.given, 700)

    def test_a_vehicle_is_not_bought_with_a_pile_of_skins(self):
        plan = self.plan({"Abrams": 1, "Flag Skin": 9, "Gold Skin": 9})
        self.assertEqual(plan.reason, Reason.NO_OFFER)

    def test_duplicates_before_last_copies(self):
        plan = self.plan({"Abrams": 1, "Jet": 1, "Tank": 3, "Truck": 2})
        self.assertNotIn("Jet", plan.give)
        self.assertEqual(plan.give, {"Abrams": 1, "Tank": 1, "Truck": 1})

    def test_reserve_keep_wishlist_and_slots(self):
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
        plan = self.plan(inventory, max_items=2)
        self.assertLessEqual(sum(plan.give.values()), 2)

    def test_tried_offers_are_not_repeated_and_never_get_cheaper(self):
        inventory = {"Abrams": 1, "Jet": 2, "Heli": 1, "Tank": 2, "Truck": 4}
        tried = []
        values = []
        for _ in range(4):
            plan = self.plan(inventory, tried=tried)
            self.assertIs(plan.action, Action.OFFER, plan.reason)
            self.assertNotIn(plan.give, tried)
            tried.append(plan.give)
            values.append(plan.trade.given)
        self.assertEqual(values, sorted(values))
        self.assertLessEqual(values[-1], 5000)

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
                min_profit_percent=chance.choice([0, 5, 20]),
                use_demand=chance.random() < 0.5,
                min_offer_percent=0,
            )
            slots = chance.randint(1, 4)

            feasible = []
            counts = [range(n + 1) for n in inventory.values()]
            for combination in itertools.product(*counts):
                give = {k: n for k, n in zip(inventory, combination, strict=True) if n}
                if not 0 < sum(combination) <= slots:
                    continue
                skins = sum(n for k, n in give.items() if kinds[k] is skin)
                share = 50 if sum(combination) <= 4 else 25
                if skins * 100 > sum(combination) * share:
                    continue
                decision = client.decide_trade(give, {"goal": 1}, rules=rules)
                if decision.action is Action.ACCEPT:
                    feasible.append(give)

            plan = client.suggest_offer(
                inventory, {"goal": 1}, rules=rules, max_items=slots
            )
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
