"""Whom to ask, price loading, stalling and what survives a restart."""

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from wttd import BotSettings, Command, PriceBook, Reason, TradeBot, TradeWindow

from .fakes import Site, Table, item

INVENTORY = {"Abrams": 1, "Jet": 2, "Tank": 4, "Truck": 4, "Boat": 3, "Buggy": 5}
PLAYERS = {"Bob": {"F-35G": 1}}


class Search(unittest.TestCase):
    def test_every_wish_of_a_player_is_asked_for(self):
        table = Table(wishlist={"F-35G": 1, "Heli": 1})
        players = {"Bob": {"Heli": 1, "F-35G": 1}, "Ann": {"F-35G": 1}}
        step = table.bot.choose(players, INVENTORY)
        self.assertEqual((step.player, step.targets), ("Bob", ("F-35G", "Heli")))
        step = table.bot.open("Bob", INVENTORY, step.targets)
        self.assertGreater(table.value(step.give), 5000)
        self.assertLessEqual(table.value(step.give), 6500)

    def test_only_what_can_be_paid_together(self):
        table = Table(wishlist={"F-35G": 1, "Heli": 1})
        step = table.bot.choose({"Bob": {"Heli": 1, "F-35G": 1}}, {"Tank": 4})
        self.assertEqual(step.targets, ("F-35G",))

    def test_a_refused_pair_is_asked_for_one_by_one(self):
        table = Table(wishlist={"F-35G": 1, "Heli": 1}, player_cooldown=0)
        players = {"Bob": {"Heli": 1, "F-35G": 1}}
        targets = table.bot.choose(players, INVENTORY).targets
        offer = table.bot.open("Bob", INVENTORY, targets).give
        table.settle(offer, {})
        table.bot.close()
        table.clock.advance(11)
        self.assertEqual(table.bot.choose(players, INVENTORY).targets, ("F-35G",))

    def test_one_of_two_wishes_gets_an_offer_of_its_own(self):
        table = Table(wishlist={"F-35G": 1, "Heli": 1})
        offer = table.bot.open("Bob", INVENTORY, ["F-35G", "Heli"]).give
        table.settle(offer, {})
        step = table.settle(offer, {"Heli": 1})
        self.assertEqual((step.command, step.targets), ("place", ("Heli",)))
        self.assertLessEqual(table.value(step.give), 1500)

    def test_cheap_items_missing_from_the_list_are_fetched_later(self):
        table = Table(wishlist={}, just_profit=True, protect_top=0)
        same = [f"Same {number}" for number in range(40)]
        for name in same:
            table.site.items[name.casefold()] = item(name, 90000)
        step = table.bot.choose(
            {"Bob": {**dict.fromkeys(same, 1), "Jet": 1}}, {"Tank": 2, "Truck": 2}
        )
        self.assertEqual(step.targets, ("Jet",))

    def test_expensive_items_do_not_hide_the_affordable_ones(self):
        table = Table(wishlist={}, just_profit=True, protect_top=0)
        names = [f"Rich {number}" for number in range(40)]
        for number, name in enumerate(names):
            table.site.items[name.casefold()] = item(name, 90000 + number, 9.0)
        players = {"Bob": {**dict.fromkeys(names, 1), "Jet": 1}}
        step = table.bot.choose(players, {"Tank": 2, "Truck": 2})
        self.assertEqual(step.targets, ("Jet",))


class Loading(unittest.TestCase):
    def setUp(self):
        self.site = Site([item(f"Item {n}", 100 + n) for n in range(300)])

    def test_the_whole_list_takes_a_few_requests(self):
        prices = PriceBook(self.site.client())
        names = [f"Item {number}" for number in range(300)]
        self.assertEqual(prices.load(names, 600), [])
        self.assertLess(self.site.requests, 20)

    def test_choosing_never_blocks_for_long(self):
        table = Table(wishlist={}, just_profit=True, protect_top=0)
        table.site.items = self.site.items
        ask = table.prices._client._transport.get_json

        def slow(path, params):
            table.clock.advance(1)
            return ask(path, params)

        table.prices._client._transport.get_json = slow
        players = {"Bob": {f"Item {number}": 1 for number in range(300)}}
        inventory = {"Item 100": 2, "Item 5": 3}
        reasons = []
        while len(reasons) < 30:
            before = table.clock()
            step = table.bot.choose(players, inventory)
            self.assertLessEqual(table.clock() - before, 4)
            reasons.append(step.reason)
            if step.reason is not Reason.LOADING_PRICES:
                break
        self.assertGreater(len(reasons), 3)
        self.assertIs(step.command, Command.REQUEST)

    def test_a_trade_waits_for_its_prices(self):
        table = Table(wishlist={"Item 200": 1})
        table.site.items = self.site.items
        ask = table.prices._client._transport.get_json

        def slow(path, params):
            table.clock.advance(1)
            return ask(path, params)

        table.prices._client._transport.get_json = slow
        inventory = {f"Item {number}": 1 for number in range(60)}
        step = table.bot.open("Bob", inventory, "Item 200")
        self.assertIs(step.reason, Reason.LOADING_PRICES)
        for _ in range(20):
            if step.command is not Command.WAIT:
                break
            table.clock.advance(2.1)
            step = table.bot.update(TradeWindow())
        self.assertIs(step.command, Command.PLACE, step.reason)

    def test_a_listed_price_is_checked_before_ready(self):
        table = Table()
        table.prices.load_all(3600)
        offer = dict(table.bot.open("Bob", INVENTORY, "F-35G").give)
        table.settle(offer, {})
        table.site.items["f-35g"]["community_price"] = "1000"
        step = table.settle(offer, {"F-35G": 1})
        self.assertIsNot(step.command, Command.READY)


class Stalling(unittest.TestCase):
    def test_changing_the_window_forever_does_not_help(self):
        table = Table()
        offer = dict(table.bot.open("Bob", INVENTORY, "F-35G").give)
        table.settle(offer, {})
        started = table.clock()
        extra = False
        while table.bot.trade_id and table.clock() - started < 3600:
            extra = not extra
            table.settle(offer, {"F-35G": 1, **({"Buggy": 1} if extra else {})})
            table.clock.advance(20)
        self.assertLess(table.clock() - started, 400)
        self.assertEqual(table.records[-1]["reason"], "too_many_changes")


class Restart(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "memory.json"
        self.table = Table()
        wall = mock.patch("wttd.trading.memory.time.time", self.table.clock)
        wall.start()
        self.addCleanup(wall.stop)

    def bot(self):
        table = self.table
        return TradeBot(
            table.prices,
            table.settings,
            log=table.records.append,
            clock=table.clock,
            memory=self.path,
        )

    def test_a_player_is_still_left_alone(self):
        self.assertIs(self.bot().choose(PLAYERS, INVENTORY).command, Command.REQUEST)
        self.table.clock.advance(11)
        step = self.bot().choose(PLAYERS, INVENTORY)
        self.assertIs(step.reason, Reason.NOTHING_WANTED)
        self.table.clock.advance(300)
        self.assertIs(self.bot().choose(PLAYERS, INVENTORY).command, Command.REQUEST)

    def test_refusals_are_remembered(self):
        for _ in range(3):
            bot = self.bot()
            offer = bot.open("Bob", INVENTORY, "F-35G").give
            bot.update(TradeWindow(offer, {}))
            self.table.clock.advance(3)
            bot.update(TradeWindow(offer, {}))
            bot.close()
        self.table.clock.advance(400)
        step = self.bot().choose(PLAYERS, INVENTORY)
        self.assertIs(step.reason, Reason.NOTHING_WANTED)

    def test_the_loss_limit_lasts_a_day(self):
        rules = replace(self.table.settings.rules, allow_loss=True)
        self.table.settings = BotSettings(rules=rules, max_session_loss=250)
        mine = {"Abrams": 1, "Jet": 1, "Buggy": 2}
        only = {**mine, "Buggy": 5}
        bot = self.bot()
        bot.open("Bob", only, "F-35G")
        bot.update(TradeWindow({"Abrams": 1, "Jet": 1}))
        for window in (TradeWindow(mine), TradeWindow(mine, {"F-35G": 1})):
            bot.update(window)
            self.table.clock.advance(3)
            step = bot.update(window)
        self.assertEqual((step.command, step.decision.trade.profit), ("ready", -200))
        bot.finish({"F-35G": 1})
        self.assertEqual(self.bot().session_loss, 200)
        self.assertEqual(self.bot()._budget(), 50)
        self.table.clock.advance(86401)
        self.assertEqual(self.bot().session_loss, 0)

    def test_a_broken_file_is_ignored(self):
        self.path.write_text('{"players": 5}', encoding="utf-8")
        with self.assertLogs("wttd.trade", "WARNING"):
            bot = self.bot()
        self.assertIs(bot.choose(PLAYERS, INVENTORY).command, Command.REQUEST)


if __name__ == "__main__":
    unittest.main()
