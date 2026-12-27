"""Every setting that tunes how a trade is judged, built or refused."""

import unittest
from dataclasses import fields

from wttd import (
    Action,
    BotSettings,
    Command,
    JsonApi,
    Profile,
    Reason,
    TradeRules,
)

from .fakes import CATALOGUE, PLAIN, Site, Table, item

ACCEPT, DECLINE, REVIEW = Action.ACCEPT, Action.DECLINE, Action.REVIEW
INVENTORY = {"Abrams": 1, "Jet": 2, "Heli": 1, "Tank": 2, "Truck": 3, "Buggy": 5}
BOB = {"Bob": {"F-35G": 1}}


class Judging(unittest.TestCase):
    def setUp(self):
        self.site = Site([*CATALOGUE, item("New", 2000, 0.0)])
        self.client = self.site.client()

    def check(self, give, receive, action, reason, **rules):
        rules = TradeRules(**{**PLAIN, **rules})
        decision = self.client.decide_trade(give, receive, rules=rules)
        self.assertEqual((decision.action, decision.reason), (action, reason))
        return decision

    def test_junk(self):
        give, receive = {"Buggy": 1}, {"Jet": 1, "Scrap": 1}
        self.check(give, receive, ACCEPT, Reason.OK)
        self.check(give, receive, DECLINE, Reason.JUNK_ITEM, reject_junk=True)
        counted = self.check(give, receive, ACCEPT, Reason.OK, junk_value_below=20)
        self.assertEqual(counted.trade.received, 2030)
        counted = self.check(give, receive, ACCEPT, Reason.OK, junk_demand_below=0.1)
        self.assertEqual(counted.trade.received, 2030)
        receive = {"Jet": 1, "Liked Skin": 1}
        counted = self.check(give, receive, ACCEPT, Reason.OK, cheap_skin_below=20)
        self.assertEqual(counted.trade.received, 2040)

    def test_skins(self):
        skins = {"Paint Skin": 2}
        self.check({"Buggy": 1}, skins, DECLINE, Reason.SKINS_ONLY)
        self.check({"Buggy": 1}, skins, ACCEPT, Reason.OK, limit_skins=False)
        give = {"Jet": 1, "Buggy": 2}
        receive = {"Jet": 1, "Paint Skin": 2}
        self.check(give, receive, DECLINE, Reason.TOO_MANY_SKINS)
        self.check(
            give,
            receive,
            ACCEPT,
            Reason.OK,
            small_trade_items=0,
            max_skin_percent=70,
        )
        give = {"Truck": 1, "Buggy": 1}
        receive = {"Rifle": 2, "Paint Skin": 2}
        self.check(give, receive, DECLINE, Reason.SKIN_PADDING)
        self.check(give, receive, ACCEPT, Reason.OK, vehicle_cover_percent=60)
        give, receive = {"Tank": 1}, {"Wreck": 1, "Paint Skin": 1}
        self.check(give, receive, DECLINE, Reason.WEAK_VEHICLE)
        self.check(give, receive, ACCEPT, Reason.OK, min_vehicle_demand=1)

    def test_demand(self):
        give, receive = {"Tank": 1}, {"Wreck": 1, "Buggy": 2}
        self.check(give, receive, ACCEPT, Reason.OK)
        decision = self.check(
            give, receive, DECLINE, Reason.DEMAND_DROP, use_demand=True
        )
        self.assertGreater(decision.required_percent, 10)
        self.check(
            give,
            receive,
            ACCEPT,
            Reason.OK,
            use_demand=True,
            demand_penalty_percent=1,
        )

    def test_demand_gain(self):
        give, receive = {"Wreck": 1, "Buggy": 2}, {"Tank": 1, "Scrap": 1}
        self.check(give, receive, DECLINE, Reason.LOW_PROFIT, use_demand=True)
        self.check(
            give,
            receive,
            ACCEPT,
            Reason.OK,
            use_demand=True,
            demand_gain_discount_percent=10,
        )

    def test_split(self):
        give, receive = {"Tank": 1}, {"Truck": 2}
        self.check(give, receive, ACCEPT, Reason.OK)
        self.check(give, receive, DECLINE, Reason.SPLIT, split_penalty_percent=5)

    def test_a_bonus_never_makes_a_trade_worse(self):
        strict = {
            "use_demand": True,
            "split_penalty_percent": 50,
            "accept_unrated": False,
        }
        self.check({"Tank": 1}, {"Heli": 1}, ACCEPT, Reason.OK, **strict)
        for bonus in ({"Buggy": 3}, {"Wreck": 1}, {"New": 1}, {"Scrap": 5}):
            with self.subTest(bonus=bonus):
                receive = {"Heli": 1, **bonus}
                self.check({"Tank": 1}, receive, ACCEPT, Reason.OK, **strict)

    def test_unrated(self):
        give, receive = {"Tank": 1}, {"New": 1}
        self.check(give, receive, ACCEPT, Reason.OK)
        strict = {"accept_unrated": False}
        self.check(give, receive, DECLINE, Reason.UNRATED_DEMAND, **strict)
        self.check(
            give, receive, REVIEW, Reason.UNRATED_DEMAND, allow_review=True, **strict
        )
        self.check(give, receive, ACCEPT, Reason.OK, wishlist={"New": 1}, **strict)

    def test_loss_for_a_wish(self):
        give, wish = {"Abrams": 1, "Jet": 1, "Buggy": 1}, {"F-35G": 1}
        rules = {"wishlist": wish, "allow_loss": True}
        self.check(give, wish, DECLINE, Reason.LOW_PROFIT, wishlist=wish)
        self.check(give, wish, DECLINE, Reason.LOW_PROFIT, allow_loss=True)
        self.check(give, wish, ACCEPT, Reason.OK, **rules)
        self.check(give, wish, DECLINE, Reason.LOSS_LIMIT, max_loss_percent=1, **rules)
        self.check(give, wish, DECLINE, Reason.LOSS_LIMIT, max_loss_value=50, **rules)

    def test_loss_allowance_never_blocks_a_profit(self):
        wish = {"F-35G": 1}
        rules = {"wishlist": wish, "allow_loss": True, "max_loss_percent": 0}
        self.check({"Abrams": 1}, wish, ACCEPT, Reason.OK, **rules)

    def test_profit_too_high(self):
        give, receive = {"Tank": 1}, {"Heli": 1}
        limit = {"max_profit_percent": 40}
        self.check(give, receive, DECLINE, Reason.PROFIT_TOO_HIGH, **limit)
        self.check(
            give, receive, REVIEW, Reason.PROFIT_TOO_HIGH, allow_review=True, **limit
        )
        self.check(give, receive, ACCEPT, Reason.OK, max_profit_percent=50)

    def test_price_swing(self):
        self.site.history["vehicles-Heli"] = [(40, 700), (1, 1500)]
        give, receive = {"Tank": 1}, {"Heli": 1}
        self.check(give, receive, ACCEPT, Reason.OK)
        limit = {"max_price_swing_percent": 40}
        self.check(give, receive, DECLINE, Reason.PRICE_UNSTABLE, **limit)
        self.check(give, {"Heli": 1, "Jet": 1}, ACCEPT, Reason.OK, **limit)
        plan = self.client.suggest_offer(
            INVENTORY, {"Heli": 1}, rules=TradeRules(**limit)
        )
        self.assertEqual(plan.reason, Reason.PRICE_UNSTABLE)


class Haggling(unittest.TestCase):
    def test_smallest_offer(self):
        client = Site().client()
        inventory = {"Abrams": 1}
        plan = client.suggest_offer(inventory, {"F-35G": 1})
        self.assertEqual(plan.reason, Reason.NO_OFFER)
        rules = TradeRules(min_offer_percent=50)
        plan = client.suggest_offer(inventory, {"F-35G": 1}, rules=rules)
        self.assertEqual(plan.give, inventory)

    def refuse(self, table):
        step = table.bot.open("Bob", INVENTORY, "F-35G")
        table.settle(step.give, {})
        table.bot.close()
        table.clock.advance(301)
        return table.value(step.give)

    def test_the_next_offer_gives_more_but_never_a_loss(self):
        table = Table(rules={"raise_percent": 5}, max_refusals=10)
        values = [self.refuse(table) for _ in range(6)]
        self.assertGreaterEqual(values[1], values[0] * 1.05)
        self.assertEqual(values, sorted(values))
        self.assertLessEqual(values[-1], 5000)

    def test_an_offer_that_was_never_seen_is_no_refusal(self):
        table = Table()
        first = table.bot.open("Bob", INVENTORY, "F-35G").give
        table.bot.close()
        self.assertEqual(table.bot.open("Bob", INVENTORY, "F-35G").give, first)

    def test_another_player_starts_from_the_first_offer(self):
        table = Table()
        first = self.refuse(table)
        step = table.bot.open("Ann", INVENTORY, "F-35G")
        self.assertEqual(table.value(step.give), first)

    def test_a_player_is_skipped_for_an_hour_only(self):
        table = Table(max_refusals=2)
        self.refuse(table)
        self.assertEqual(table.bot.choose(BOB, INVENTORY).player, "Bob")
        self.refuse(table)
        step = table.bot.choose(BOB, INVENTORY)
        self.assertEqual(step.reason, Reason.NOTHING_WANTED)
        table.clock.advance(3600)
        self.assertEqual(table.bot.choose(BOB, INVENTORY).player, "Bob")

    def test_player_cooldown(self):
        table = Table(player_cooldown=20)
        table.bot.choose(BOB, INVENTORY)
        table.clock.advance(11)
        step = table.bot.choose(BOB, INVENTORY)
        self.assertEqual(step.reason, Reason.NOTHING_WANTED)
        table.clock.advance(10)
        self.assertEqual(table.bot.choose(BOB, INVENTORY).player, "Bob")


class Session(unittest.TestCase):
    def test_losses_add_up_to_the_limit(self):
        table = Table(
            wishlist={"F-35G": 5},
            rules={"allow_loss": True, "min_offer_percent": 100},
            max_session_loss=150,
        )
        only = {"Bundle": 1}
        table.site.items["bundle"] = item("Bundle", 5100)
        for player, expected in (("Bob", Command.PLACE), ("Ann", Command.DECLINE)):
            step = table.bot.open(player, only, "F-35G")
            self.assertIs(step.command, expected, step.reason)
            if step.command is Command.PLACE:
                table.settle(only, {})
                step = table.settle(only, {"F-35G": 1})
                self.assertIs(step.command, Command.READY, step.reason)
                table.bot.finish({"F-35G": 1})
                self.assertEqual(table.bot.session_loss, 100)

    def test_just_profit_percent(self):
        for percent, action in ((10, Command.REQUEST), (120, Command.IDLE)):
            with self.subTest(percent=percent):
                table = Table(
                    wishlist={},
                    just_profit=True,
                    just_profit_percent=percent,
                    protect_top=0,
                )
                step = table.bot.choose({"Bob": {"Jet": 1}}, {"Tank": 1, "Truck": 1})
                self.assertIs(step.command, action, step.reason)

    def test_gift_threshold(self):
        for percent, reason in ((50, Reason.OFFER), (90, Reason.GIFT)):
            with self.subTest(percent=percent):
                rules = {"gift_below_percent": percent, "accept_gifts": False}
                table = Table(rules=rules)
                table.bot.open("Ann", {"Abrams": 1, "Heli": 1})
                step = table.settle({}, {"F-35G": 1, "Buggy": 1})
                self.assertEqual(step.reason, reason)


class Building(unittest.TestCase):
    def test_a_wishlist_is_enough(self):
        settings = BotSettings.create(wishlist={"Jet": 1})
        self.assertEqual(settings, BotSettings(rules=TradeRules(wishlist={"Jet": 1})))

    def test_profiles_can_be_changed(self):
        careful = BotSettings.create(Profile.CAREFUL)
        self.assertEqual(careful.rules.min_profit_percent, 5)
        self.assertEqual(BotSettings.create(profile="careful"), careful)
        own = BotSettings.create("careful", min_profit_percent=1, settle_time=1)
        self.assertEqual((own.rules.min_profit_percent, own.settle_time), (1, 1))
        self.assertTrue(own.rules.use_demand)

    def test_every_profile_trades(self):
        for profile in Profile:
            with self.subTest(profile=profile):
                table = Table()
                settings = BotSettings.create(profile, wishlist={"F-35G": 1})
                table.settings = settings
                table.bot.configure(settings)
                offer = table.bot.open("Bob", INVENTORY, "F-35G").give
                table.settle(offer, {})
                step = table.settle(offer, {"F-35G": 1, "Buggy": 1})
                self.assertIs(step.command, Command.READY, step.reason)

    def test_mistakes_are_named(self):
        with self.assertRaisesRegex(ValueError, "did you mean min_profit_percent"):
            BotSettings.create(min_proft_percent=1)
        with self.assertRaisesRegex(ValueError, "balanced"):
            BotSettings.create("greedy")
        with self.assertRaises(ValueError):
            BotSettings.create(rules=TradeRules())

    def test_wrong_values_are_refused(self):
        listed = {"wishlist", "reserve"}
        for entry in (*fields(TradeRules), *fields(BotSettings)):
            if entry.name == "rules":
                continue
            wrong = [object(), "yes", -101]
            if entry.name not in listed:
                wrong.append({"a": 1})
            for value in wrong:
                with (
                    self.subTest(name=entry.name, value=value),
                    self.assertRaises(ValueError),
                ):
                    BotSettings.create(**{entry.name: value})

    def test_json(self):
        api = JsonApi(Site().client(), log=lambda record: None)

        def judge(settings):
            return api.handle(
                {"give": {"Tank": 1}, "receive": {"Truck": 2}, "settings": settings}
            )

        self.assertEqual(judge(PLAIN)["result"]["action"], "accept")
        careful = judge({"profile": "careful"})
        self.assertEqual(careful["result"]["action"], "decline")
        for wrong in ({"profile": "x"}, {"profile": []}, {"cls": 1}, {"rules": {}}):
            with self.subTest(wrong=wrong):
                self.assertFalse(judge(wrong)["ok"])


if __name__ == "__main__":
    unittest.main()
