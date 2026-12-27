"""What is accepted, refused and left to a person."""

import unittest

from wttd import Action, Reason, TradeRules

from .fakes import PLAIN, Site, item

ACCEPT, DECLINE, REVIEW = Action.ACCEPT, Action.DECLINE, Action.REVIEW


class Rules(unittest.TestCase):
    def setUp(self):
        self.client = Site().client()

    def check(self, give, receive, action, reason, **rules):
        rules = TradeRules(**{**PLAIN, **rules})
        decision = self.client.decide_trade(give, receive, rules=rules)
        self.assertEqual(
            (decision.action, decision.reason),
            (action, reason),
            f"{give} -> {receive}",
        )
        return decision

    def test_only_random_skins_are_refused(self):
        self.check({"Buggy": 1}, {"Paint Skin": 2}, DECLINE, Reason.SKINS_ONLY)
        self.check({"Buggy": 1}, {"Dragon Skin": 1, "Gold Skin": 1}, ACCEPT, Reason.OK)

    def test_a_skin_you_asked_for_is_not_junk(self):
        self.check(
            {"Buggy": 1},
            {"Gold Skin": 1},
            ACCEPT,
            Reason.OK,
            wishlist={"Gold Skin": 1},
        )

    def test_a_cheap_freebie_never_spoils_a_trade(self):
        for freebie in ("Flag Skin", "Mud Skin", "Liked Skin", "Scrap"):
            with self.subTest(freebie=freebie):
                self.check({"Buggy": 1}, {"Jet": 1, freebie: 1}, ACCEPT, Reason.OK)
        decision = self.check(
            {"Buggy": 1}, {"Mud Skin": 1, "Scrap": 1}, DECLINE, Reason.JUNK_ITEM
        )
        self.assertEqual(decision.items, ("Mud Skin", "Scrap"))

    def test_one_more_random_skin_never_spoils_a_trade(self):
        give = {"Buggy": 2, "Rifle": 1}
        for skins in range(1, 30):
            with self.subTest(skins=skins):
                receive = {"Truck": 1, "Paint Skin": skins}
                self.check(give, receive, ACCEPT, Reason.OK)
        give, solid = {"Paint Skin": 3}, {"Rifle": 1, "Buggy": 2}
        for skins in range(1, 30):
            with self.subTest(skins=skins):
                receive = {**solid, "Paint Skin": skins}
                self.check(give, receive, ACCEPT, Reason.OK)

    def test_a_skin_next_to_medals_is_a_bonus(self):
        decision = self.client.decide_trade(
            {"Jet": 1}, {"Flag Skin": 1}, receive_medals=2600
        )
        self.assertEqual((decision.action, decision.reason), (ACCEPT, Reason.OK))
        decision = self.client.decide_trade(
            {"Jet": 1},
            {"Paint Skin": 20},
            receive_medals=100,
            rules=TradeRules(**PLAIN),
        )
        self.assertEqual(decision.reason, Reason.SKINS_ONLY)

    def test_junk_counts_as_nothing(self):
        decision = self.check({"Buggy": 1}, {"Jet": 1, "Scrap": 1}, ACCEPT, Reason.OK)
        self.assertEqual(decision.trade.received, 2000)

    def test_large_trades_take_few_random_skins_to_pay(self):
        solid = {"Jet": 4, "Heli": 2}
        give = {"F-35I": 1, "Jet": 1, "Buggy": 2}
        self.check(give, {**solid, "Paint Skin": 2}, ACCEPT, Reason.OK)
        receive = {**solid, "Paint Skin": 3}
        self.check(give, receive, ACCEPT, Reason.OK)
        give = {**give, "Buggy": 3}
        self.check(give, receive, DECLINE, Reason.TOO_MANY_SKINS)
        self.check(
            {"Jet": 1, "Buggy": 2},
            {"Jet": 1, "Paint Skin": 2},
            DECLINE,
            Reason.TOO_MANY_SKINS,
        )

    def test_small_trade_half_skins_needs_a_wanted_vehicle(self):
        self.check({"Tank": 1}, {"Jet": 1, "Gold Skin": 1}, ACCEPT, Reason.OK)
        self.check(
            {"Tank": 1}, {"Wreck": 1, "Paint Skin": 1}, DECLINE, Reason.WEAK_VEHICLE
        )

    def test_random_skins_may_not_carry_the_price(self):
        receive = {"Rifle": 2, "Paint Skin": 2}
        self.check({"Truck": 1, "Buggy": 1}, receive, DECLINE, Reason.SKIN_PADDING)
        self.check({"Buggy": 4}, receive, ACCEPT, Reason.OK)

    def test_unknown_or_unpriced_is_never_zero(self):
        self.check({"Buggy": 1}, {"F-35": 1}, REVIEW, Reason.UNKNOWN_ITEM)
        self.check({"Buggy": 1}, {"Ghost": 1}, REVIEW, Reason.UNPRICED_ITEM)
        self.check({"Ghost": 1}, {"Jet": 1}, REVIEW, Reason.UNPRICED_ITEM)

    def test_names_match_exactly_or_by_id(self):
        decision = self.check({"Buggy": 1}, {"F-35": 1}, REVIEW, Reason.UNKNOWN_ITEM)
        self.assertIn("F-35G", decision.suggestions)
        self.check(
            {"Tank": 1},
            {"Jet": 1},
            DECLINE,
            Reason.PROTECTED_ITEM,
            keep=["vehicles-tank"],
        )

    def test_no_loss_unless_you_ask_for_one(self):
        give = {"Abrams": 1, "Jet": 1, "Buggy": 1}
        self.check(give, {"F-35G": 1}, DECLINE, Reason.LOW_PROFIT)
        self.check(give, {"F-35G": 1}, ACCEPT, Reason.OK, min_profit_percent=-5)
        self.check({"Abrams": 1, "Jet": 1}, {"F-35G": 1}, ACCEPT, Reason.OK)

    def test_extras_count_for_the_trade(self):
        rules = TradeRules(wishlist={"F-35G": 1})
        receive = {"F-35G": 1, "Abrams": 1}
        decision = self.client.decide_trade({"Heli": 1}, receive, rules=rules)
        self.assertEqual(decision.trade.received, 8000)

    def test_every_copy_of_a_wish_is_counted(self):
        rules = TradeRules(wishlist={"F-35G": 1})
        decision = self.client.decide_trade({"F-35I": 1}, {"F-35G": 2}, rules=rules)
        self.assertEqual((decision.action, decision.trade.received), (ACCEPT, 10000))

    def test_only_accepted_rarities_are_taken(self):
        catalogue = [
            item("Plain", 500),
            item("Top", 900, rarity="Mythic"),
            item("Buggy", 100),
        ]
        client = Site(catalogue).client()

        def judge(receive, **rules):
            rules = TradeRules(accept_rarities=["mythic"], **rules)
            return client.decide_trade({"Buggy": 1}, receive, rules=rules)

        self.assertIs(judge({"Top": 1}).action, ACCEPT)
        decision = judge({"Top": 1, "Plain": 1})
        self.assertEqual(
            (decision.reason, decision.items), (Reason.UNWANTED_RARITY, ("Plain",))
        )
        self.assertIs(judge({"Plain": 1}, wishlist={"Plain": 1}).action, ACCEPT)

    def test_only_accepted_sections_are_taken(self):
        self.check(
            {"Buggy": 1},
            {"Jet": 1},
            DECLINE,
            Reason.UNWANTED_TYPE,
            accept_types=["weapons"],
        )
        self.check(
            {"Buggy": 1}, {"Rifle": 1}, ACCEPT, Reason.OK, accept_types=["Weapons"]
        )
        self.check(
            {"Buggy": 1}, {"Jet": 1}, ACCEPT, Reason.OK, accept_types=["vehicle"]
        )


if __name__ == "__main__":
    unittest.main()
