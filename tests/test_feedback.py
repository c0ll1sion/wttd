"""Behaviour found wrong while trying the bot in real trades."""

import unittest

from wttd import (
    Action,
    AmbiguousItemError,
    Command,
    PriceBook,
    Reason,
    TradeRules,
    TradeWindow,
)

from .fakes import CATALOGUE, Site, Table, item

INVENTORY = {
    "Abrams": 1,
    "Jet": 2,
    "Heli": 1,
    "Tank": 2,
    "Truck": 3,
    "Boat": 3,
    "Buggy": 5,
    "Rifle": 1,
    "Gold Skin": 1,
}
BOB = {"Bob": {"F-35G": 1}}
POOR = {"Gold Skin": 1, "Flag Skin": 2, "Buggy": 1}
SKINNED = {"Abrams": 1, "Gold Skin": 1, "Flag Skin": 1, "Dragon Skin": 1}


def placed(table, inventory=INVENTORY, target="F-35G", **kwargs):
    """Ask for ``target``, place the offer and return the step."""
    step = table.bot.open("Rival", inventory, target, **kwargs)
    assert step.command is Command.PLACE, (step.command, step.reason)
    table.settle(step.give, {}, give_medals=step.give_medals)
    return step


def asked(table, inventory=INVENTORY, **kwargs):
    """The other player sends the request."""
    step = table.bot.open("Ann", inventory, **kwargs)
    assert step.reason is Reason.WAITING_FOR_ITEM, step.reason
    return table


class Choosing(unittest.TestCase):
    def test_a_player_is_left_alone_after_leaving(self):
        table = Table()
        self.assertEqual(table.bot.choose(BOB, INVENTORY).player, "Bob")
        table.bot.open("Bob", INVENTORY, "F-35G")
        table.bot.close()
        table.clock.advance(11)
        step = table.bot.choose(BOB, INVENTORY)
        self.assertEqual(step.reason, Reason.NOTHING_WANTED)
        table.clock.advance(300)
        self.assertEqual(table.bot.choose(BOB, INVENTORY).player, "Bob")

    def test_a_completed_trade_needs_no_pause(self):
        table = Table(wishlist={"F-35G": 2})
        table.bot.choose(BOB, INVENTORY)
        table.bot.open("Bob", INVENTORY, "F-35G")
        table.bot.finish({"F-35G": 1})
        table.clock.advance(11)
        self.assertEqual(table.bot.choose(BOB, INVENTORY).player, "Bob")

    def test_just_profit_works_without_a_wishlist(self):
        players = {"Bob": {"Jet": 1, "Scrap": 1}}
        step = Table(wishlist={}).bot.choose(players, INVENTORY)
        self.assertEqual(step.reason, Reason.NOTHING_WANTED)
        table = Table(wishlist={}, just_profit=True)
        self.assertEqual(table.bot.choose(players, INVENTORY).targets, ("Jet",))

    def test_just_profit_answers_any_item(self):
        table = asked(Table(wishlist={}, just_profit=True))
        step = table.settle({}, {"Jet": 1})
        self.assertIs(step.command, Command.PLACE, step.reason)
        self.assertLessEqual(table.value(step.give), 2000 / 1.1)
        self.assertIs(table.settle(step.give, {"Jet": 1}).command, Command.READY)


class Building(unittest.TestCase):
    def test_sections_to_pay_with_first(self):
        catalogue = [
            item("goal", 1000),
            item("Car", 500),
            item("Gun", 500, kind="weapons"),
        ]
        client = Site(catalogue).client()
        for first, expected in (("weapons", "Gun"), ("vehicles", "Car")):
            with self.subTest(first=first):
                rules = TradeRules(give_first=[first])
                inventory = {"Car": 2, "Gun": 2}
                plan = client.suggest_offer(inventory, {"goal": 1}, rules=rules)
                self.assertEqual(plan.give, {expected: 2})

    def test_extra_copies_are_only_a_bonus(self):
        table = Table()
        offer = placed(table).give
        step = table.settle(offer, {"F-35G": 2})
        self.assertIs(step.command, Command.READY, step.reason)
        self.assertEqual(step.decision.trade.received, 10000)

    def test_putting_the_item_back_changes_nothing(self):
        table = Table()
        offer = placed(table).give
        table.settle(offer, {"F-35G": 1})
        self.assertIs(table.settle(offer, {}).command, Command.WAIT)
        step = table.settle(offer, {"F-35G": 1})
        self.assertIs(step.command, Command.READY, step.reason)

    def test_spare_copies_of_a_wish_are_tradable(self):
        client = Site().client()
        rules = TradeRules(wishlist={"Jet": 1})
        inventory = {"Jet": 3, "Heli": 1}
        plan = client.suggest_offer(inventory, {"F-35G": 1}, rules=rules)
        self.assertEqual(plan.give, {"Jet": 2})

    def test_spare_copies_of_a_wish_are_tradable_for_the_bot(self):
        table = Table(wishlist={"F-35G": 1, "Jet": 1})
        step = table.bot.open("Rival", {"Jet": 3, "Heli": 1}, "F-35G")
        self.assertEqual(step.give, {"Jet": 2})


class Completing(unittest.TestCase):
    def test_another_wish_first_does_not_end_the_trade(self):
        table = Table(wishlist={"F-35G": 1, "Scrap": 1})
        offer = placed(table).give
        step = table.settle(offer, {"Scrap": 1})
        self.assertEqual(
            (step.command, step.reason), (Command.WAIT, Reason.WAITING_FOR_ITEM)
        )
        step = table.settle(offer, {"Scrap": 1, "F-35G": 1})
        if step.command is Command.PLACE:
            window = TradeWindow(step.give, {"Scrap": 1, "F-35G": 1})
            step = table.bot.update(window)
        self.assertIs(step.command, Command.READY, step.reason)

    def test_an_incomplete_trade_still_times_out(self):
        table = Table(wishlist={"F-35G": 1, "Scrap": 1})
        offer = placed(table).give
        table.settle(offer, {"Scrap": 1})
        table.clock.advance(table.settings.item_timeout)
        step = table.bot.update(TradeWindow(offer, {"Scrap": 1}))
        self.assertEqual((step.command, step.reason), (Command.DECLINE, Reason.TIMEOUT))

    def test_just_profit_waits_for_more_than_filler(self):
        for first in ("Scrap", "Mud Skin", "Flag Skin", "Buggy"):
            with self.subTest(first=first):
                table = Table(just_profit=True)
                offer = placed(table).give
                step = table.settle(offer, {first: 1})
                self.assertIs(step.command, Command.WAIT, step.reason)
                step = asked(Table(just_profit=True)).settle({}, {first: 1})
                self.assertIs(step.command, Command.WAIT, step.reason)

    def test_filler_never_reopens_a_just_profit_trade(self):
        table = Table(just_profit=True)
        offer = placed(table).give
        for count in range(1, 15):
            receive = {"F-35G": 1, "Scrap": count, "Mud Skin": count}
            step = table.settle(offer, receive)
            self.assertIs(step.command, Command.READY, step.reason)

    def test_a_smaller_medal_offer_keeps_the_sale_open(self):
        table = asked(Table(rules={"sell": ["Jet"]}))
        offer = table.settle({}, {}, receive_medals=2600).give
        step = table.settle(offer, {}, receive_medals=100)
        self.assertIs(step.command, Command.WAIT, step.reason)
        step = table.settle(offer, {}, receive_medals=2600)
        self.assertIs(step.command, Command.READY, step.reason)


class Medals(unittest.TestCase):
    def test_all_in_medals_with_the_cheapest_skin(self):
        table = Table(rules={"medal_percent": 100})
        step = placed(table, SKINNED, medals=10000)
        self.assertEqual(step.give, {"Flag Skin": 1})
        self.assertGreaterEqual(60 + 0.9 * step.give_medals, 5000 / 1.15)
        self.assertLessEqual(60 + step.give_medals, 5000)
        window = {"give_medals": step.give_medals}
        ready = table.settle(step.give, {"F-35G": 1}, **window)
        self.assertIs(ready.command, Command.READY, ready.reason)
        self.assertEqual(ready.decision.trade.given, 60 + step.give_medals)

    def test_part_in_medals(self):
        table = Table(rules={"medal_percent": 50})
        step = table.bot.open("Rival", INVENTORY, "F-35G", medals=10000)
        self.assertEqual(step.give_medals, 2416)
        worth = table.value(step.give) + int(0.9 * step.give_medals)
        self.assertGreaterEqual(worth, 5000 / 1.15)
        self.assertLessEqual(table.value(step.give) + step.give_medals, 5000)

    def test_missing_medals_are_asked_for_again(self):
        table = Table(rules={"medal_percent": 100})
        step = table.bot.open("Rival", SKINNED, "F-35G", medals=10000)
        again = table.settle(step.give, {})
        self.assertEqual(
            (again.command, again.give_medals), (Command.PLACE, step.give_medals)
        )

    def test_no_medals_unless_set(self):
        step = Table().bot.open("Rival", INVENTORY, "F-35G", medals=10000)
        self.assertEqual(step.give_medals, 0)

    def test_selling_for_their_medals(self):
        table = asked(Table(rules={"sell": ["Jet"]}))
        step = table.settle({}, {}, receive_medals=100)
        self.assertIs(step.command, Command.WAIT, step.reason)
        step = table.settle({}, {}, receive_medals=2600)
        self.assertEqual((step.command, step.give), (Command.PLACE, {"Jet": 1}))
        ready = table.settle(step.give, {}, receive_medals=2600)
        self.assertIs(ready.command, Command.READY, ready.reason)


class Judging(unittest.TestCase):
    def test_medals_or_another_item_first_are_waited_for(self):
        table = Table()
        offer = placed(table).give
        step = table.settle(offer, {}, receive_medals=100)
        self.assertIs(step.command, Command.WAIT, step.reason)
        step = table.settle(offer, {"Buggy": 1})
        self.assertIs(step.command, Command.WAIT, step.reason)
        step = table.settle(offer, {"Buggy": 1, "F-35G": 1})
        self.assertIs(step.command, Command.READY, step.reason)

    def test_a_cheap_freebie_does_not_kill_the_trade(self):
        table = Table()
        offer = placed(table).give
        step = table.settle(offer, {"F-35G": 1, "Mud Skin": 1})
        self.assertIs(step.command, Command.READY, step.reason)

    def test_a_huge_win_is_taken_as_it_is(self):
        table = Table(wishlist={"Truck": 1, "Jet": 1})
        inventory = {"Heli": 1, "Buggy": 5, "Boat": 2}
        offer = placed(table, inventory, "Truck").give
        receive = {"Truck": 1, "Jet": 1, "F-35I": 1, "Ghost": 1}
        step = table.settle(offer, receive)
        self.assertIs(step.command, Command.READY, step.reason)

    def test_a_gift_gets_the_cheapest_skin(self):
        table = asked(Table(), POOR)
        step = table.settle({}, {"F-35I": 1})
        self.assertEqual((step.command, step.give), (Command.PLACE, {"Flag Skin": 1}))
        step = table.settle(step.give, {"F-35I": 1})
        self.assertIs(step.command, Command.READY, step.reason)

    def test_no_gifts_declines_at_once(self):
        table = asked(Table(rules={"accept_gifts": False}), POOR)
        step = table.settle({}, {"F-35I": 1})
        self.assertEqual((step.command, step.reason), (Command.DECLINE, Reason.GIFT))

    def test_half_of_the_price_still_gets_a_real_offer(self):
        table = asked(Table(wishlist={"F-35I": 1}), {"Abrams": 1, "Jet": 1})
        step = table.settle({}, {"F-35I": 1})
        self.assertEqual(step.give, {"Abrams": 1, "Jet": 1})

    def test_a_trade_they_started_is_traded_by_itself(self):
        table = asked(Table())
        step = table.settle({}, {"F-35G": 1})
        self.assertIs(step.command, Command.PLACE, step.reason)
        step = table.settle(step.give, {"F-35G": 1})
        self.assertIs(step.command, Command.READY, step.reason)

    def test_legendaries_are_never_junk(self):
        catalogue = [*CATALOGUE, item("Relic", 30, 0.5, rarity="Legendary")]
        client = Site(catalogue).client()
        decision = client.decide_trade({"Buggy": 1}, {"Jet": 1, "Relic": 1})
        self.assertEqual(decision.trade.received, 2030)

    def test_more_vehicles_without_a_loss_are_accepted(self):
        client = Site().client()
        give, receive = {"Tank": 2}, {"Boat": 4, "Truck": 2}
        decision = client.decide_trade(give, receive)
        self.assertEqual(
            (decision.action, decision.required_percent), (Action.ACCEPT, 0)
        )

    def test_reserve_holds_in_a_verdict(self):
        client = Site().client()
        rules = TradeRules(reserve={"Jet": 1})

        def judge(owned):
            return client.decide_trade(
                {"Jet": 2}, {"F-35G": 1}, rules=rules, inventory={"Jet": owned}
            )

        self.assertEqual(judge(2).reason, Reason.PROTECTED_ITEM)
        self.assertIs(judge(3).action, Action.ACCEPT)

    def test_reserve_ignores_case_and_covers_ids(self):
        inventory = {"Jet": 3, "Heli": 1}
        for name in ("jet", "vehicles-Jet"):
            with self.subTest(name=name):
                table = Table(
                    wishlist={"F-35G": 1, "Jet": 1}, rules={"reserve": {name: 3}}
                )
                step = table.bot.open("Rival", inventory, "F-35G")
                self.assertNotIn("Jet", step.give)


class Running(unittest.TestCase):
    def test_prices_are_checked_again_before_ready(self):
        table = Table()
        offer = placed(table).give
        ready = table.settle(offer, {"F-35G": 1})
        window = TradeWindow(offer, {"F-35G": 1})
        table.site.items["f-35g"]["community_price"] = "3000"
        table.clock.advance(61)
        self.assertFalse(table.bot.confirm(ready.revision, window))
        self.assertIsNot(table.bot.update(window).command, Command.READY)

    def test_there_is_time_to_think_after_ready(self):
        table = Table()
        offer = placed(table).give
        table.settle(offer, {"F-35G": 1})
        window = TradeWindow(offer, {"F-35G": 1})
        table.clock.advance(100)
        self.assertEqual(table.bot.update(window).reason, Reason.AWAITING_PARTNER)
        table.clock.advance(30)
        self.assertEqual(table.bot.update(window).reason, Reason.TIMEOUT)

    def test_a_trade_nobody_closed_does_not_block(self):
        table = Table()
        table.bot.open("Rival", INVENTORY, "F-35G")
        self.assertEqual(table.bot.choose(BOB, INVENTORY).reason, Reason.BUSY)
        table.clock.advance(31)
        self.assertIs(table.bot.choose(BOB, INVENTORY).command, Command.REQUEST)


class Twins(Site):
    """A site with two different items under one name."""

    def __init__(self):
        super().__init__()
        self.twins = [item("Desert", 5), item("Desert", 500, kind="skins")]

    def get_json(self, path, params):
        if path == "/api/search" and "desert" in params["q"].casefold():
            return [dict(entry) for entry in self.twins]
        return super().get_json(path, params)


class Names(unittest.TestCase):
    def test_namesakes_are_never_guessed(self):
        client = Twins().client()
        with self.assertRaises(AmbiguousItemError) as caught:
            client.find("Desert")
        self.assertEqual(
            caught.exception.suggestions, ["vehicles-Desert", "skins-Desert"]
        )
        prices = PriceBook(client)
        with self.assertRaises(AmbiguousItemError):
            prices.find("desert", max_age=600)
        self.assertEqual(prices.find("skins-Desert", max_age=600).value, 500)
        decision = client.decide_trade({"Buggy": 1}, {"Desert": 1})
        self.assertEqual(
            (decision.action, decision.reason), (Action.REVIEW, Reason.UNKNOWN_ITEM)
        )


if __name__ == "__main__":
    unittest.main()
