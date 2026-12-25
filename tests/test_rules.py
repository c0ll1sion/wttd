"""What is accepted, refused and left to a person."""

import unittest

from wttd import Action, Reason, TradeRules

from .fakes import Site, item

ACCEPT, DECLINE, REVIEW = Action.ACCEPT, Action.DECLINE, Action.REVIEW


class Rules(unittest.TestCase):
    def setUp(self):
        self.client = Site().client()

    def check(self, give, receive, action, reason, **rules):
        decision = self.client.decide_trade(give, receive, rules=TradeRules(**rules))
        self.assertEqual(
            (decision.action, decision.reason),
            (action, reason),
            f"{give} -> {receive}",
        )
        return decision

    def test_only_skins_are_junk(self):
        self.check(
            {"Buggy": 1}, {"Dragon Skin": 1, "Gold Skin": 1}, DECLINE, Reason.SKINS_ONLY
        )

    def test_a_skin_you_asked_for_is_not_junk(self):
        self.check(
            {"Buggy": 1},
            {"Gold Skin": 1},
            ACCEPT,
            Reason.OK,
            wishlist={"Gold Skin": 1},
        )

    def test_cheap_skins_spoil_a_trade_unless_legendary_or_mythic(self):
        self.check(
            {"Buggy": 1},
            {"Jet": 1, "Flag Skin": 1, "Mud Skin": 1},
            DECLINE,
            Reason.JUNK_ITEM,
        )
        self.check({"Buggy": 1}, {"Jet": 1, "Liked Skin": 1}, DECLINE, Reason.JUNK_ITEM)
        self.check({"Buggy": 1}, {"Jet": 1, "Myth Skin": 1}, ACCEPT, Reason.OK)

    def test_junk_vehicle(self):
        decision = self.check(
            {"Buggy": 1}, {"Jet": 1, "Scrap": 1}, DECLINE, Reason.JUNK_ITEM
        )
        self.assertEqual(decision.items, ("Scrap",))
        self.check(
            {"Buggy": 1}, {"Jet": 1, "Scrap": 1}, ACCEPT, Reason.OK, reject_junk=False
        )

    def test_large_trades_take_few_skins(self):
        solid = {"Jet": 4, "Heli": 2}
        self.check(
            {"Buggy": 1},
            {**solid, "Gold Skin": 2},
            ACCEPT,
            Reason.OK,
            split_penalty_percent=0,
        )
        self.check(
            {"Buggy": 1}, {**solid, "Gold Skin": 3}, DECLINE, Reason.TOO_MANY_SKINS
        )
        self.check(
            {"Buggy": 1}, {"Jet": 1, "Gold Skin": 2}, DECLINE, Reason.TOO_MANY_SKINS
        )

    def test_small_trade_half_skins_needs_a_wanted_vehicle(self):
        self.check(
            {"Tank": 1},
            {"Jet": 1, "Gold Skin": 1},
            ACCEPT,
            Reason.OK,
            use_demand=False,
            split_penalty_percent=0,
        )
        self.check(
            {"Tank": 1},
            {"Wreck": 1, "Gold Skin": 1},
            DECLINE,
            Reason.WEAK_VEHICLE,
            use_demand=False,
        )

    def test_skins_may_not_carry_the_price(self):
        rules = {"use_demand": False, "split_penalty_percent": 0}
        self.check(
            {"Jet": 1},
            {"Heli": 1, "Dragon Skin": 1},
            DECLINE,
            Reason.SKIN_PADDING,
            **rules,
        )
        self.check(
            {"Heli": 1}, {"Heli": 1, "Dragon Skin": 1}, ACCEPT, Reason.OK, **rules
        )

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

    def test_loss_only_for_a_wishlist_item_and_within_both_limits(self):
        wish = {"F-35G": 1}
        self.check(
            {"Abrams": 1, "Jet": 1, "Buggy": 2},
            {"F-35G": 1},
            DECLINE,
            Reason.LOW_PROFIT,
            wishlist=wish,
        )
        self.check(
            {"Abrams": 1, "Jet": 1, "Buggy": 2},
            {"F-35G": 1},
            ACCEPT,
            Reason.OK,
            wishlist=wish,
            allow_loss=True,
        )
        self.check(
            {"Abrams": 1, "Jet": 1, "Truck": 1},
            {"F-35G": 1},
            DECLINE,
            Reason.LOSS_LIMIT,
            wishlist=wish,
            allow_loss=True,
        )
        self.check(
            {"Abrams": 1, "Jet": 1, "Buggy": 2},
            {"F-35G": 1},
            DECLINE,
            Reason.LOSS_LIMIT,
            wishlist=wish,
            allow_loss=True,
            max_loss_value=150,
        )

    def test_unwanted_extras_are_not_counted(self):
        receive = {"F-35G": 1, "Abrams": 1}
        rules = {"wishlist": {"F-35G": 1}}
        self.check({"F-35I": 1}, receive, DECLINE, Reason.LOW_PROFIT, **rules)
        self.check(
            {"F-35I": 1},
            receive,
            DECLINE,
            Reason.LOW_PROFIT,
            **rules,
            count_unwanted_items=False,
        )
        decision = self.client.decide_trade(
            {"Heli": 1}, receive, rules=TradeRules(**rules)
        )
        self.assertEqual(decision.trade.received, 5000)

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
        # What you wished for is taken whatever its rarity.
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
