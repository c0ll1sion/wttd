"""The trade flow, including the points under "how to tell that it works"."""

import json
import unittest
from dataclasses import asdict

from wttd import Action, Command, Reason, TradeWindow, Wish

from .fakes import Table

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


NO_JET = {name: count for name, count in INVENTORY.items() if name != "Jet"}


def opened(table, inventory=INVENTORY, player="Rival", target="F-35G"):
    step = table.bot.open(player, inventory, target)
    assert step.command is Command.PLACE, (step.command, step.reason)
    return step


class Targets(unittest.TestCase):
    def test_wishlist_decides_whom_to_ask(self):
        table = Table(wishlist={"F-35G": 1, "Jet": 1})
        players = {"Ann": {"Jet": 1}, "Bob": {"F-35G": 1}, "Cat": {"F-35I": 1}}
        step = table.bot.choose(players, {"Abrams": 1, "Heli": 3, "Tank": 2})
        self.assertEqual(
            (step.command, step.player, step.targets),
            (Command.REQUEST, "Bob", ("F-35G",)),
        )

    def test_priority_beats_value(self):
        table = Table(wishlist={"F-35G": 1, "Jet": Wish(priority=1)})
        players = {"Bob": {"F-35G": 1}, "Ann": {"Jet": 1}}
        self.assertEqual(table.bot.choose(players, NO_JET).targets, ("Jet",))

    def test_nobody_has_a_wish(self):
        step = Table().bot.choose({"Cat": {"F-35I": 1}}, INVENTORY)
        self.assertEqual(step.reason, Reason.NOTHING_WANTED)

    def test_unaffordable_target_is_not_asked_for(self):
        step = Table().bot.choose({"Bob": {"F-35G": 1}}, {"Buggy": 1})
        self.assertEqual(step.reason, Reason.NOTHING_WANTED)

    def test_cooldown_and_one_trade_at_a_time(self):
        table = Table()
        players = {"Bob": {"F-35G": 1}}
        self.assertIs(table.bot.choose(players, INVENTORY).command, Command.REQUEST)
        self.assertEqual(table.bot.choose(players, INVENTORY).reason, Reason.COOLDOWN)
        table.clock.advance(11)
        opened(table)
        self.assertEqual(table.bot.choose(players, INVENTORY).reason, Reason.BUSY)
        self.assertEqual(table.bot.open("Rival", INVENTORY).reason, Reason.BUSY)


class Flow(unittest.TestCase):
    def test_accept_after_the_item_is_in(self):
        table = Table()
        offer = opened(table).give
        step = table.settle(offer, {})
        self.assertEqual(step.reason, Reason.WAITING_FOR_ITEM)
        step = table.settle(offer, {"F-35G": 1})
        self.assertIs(step.command, Command.READY)
        self.assertTrue(
            table.bot.confirm(step.revision, TradeWindow(offer, {"F-35G": 1}))
        )

    def test_nothing_happens_while_the_window_changes(self):
        table = Table()
        offer = opened(table).give
        step = table.bot.update(TradeWindow(offer, {"F-35G": 1}))
        self.assertEqual(step.reason, Reason.SETTLING)

    def test_script_must_place_exactly_the_offer(self):
        table = Table()
        offer = opened(table).give
        extra = {**offer, "Buggy": offer.get("Buggy", 0) + 1}
        step = table.settle(extra, {"F-35G": 1})
        self.assertEqual((step.command, step.give), (Command.PLACE, offer))
        table.clock.advance(91)
        step = table.bot.update(TradeWindow(extra, {"F-35G": 1}))
        self.assertEqual(step.reason, Reason.PLACEMENT_FAILED)

    def test_swap_right_before_ready_never_passes(self):
        table = Table()
        offer = opened(table).give
        table.settle(offer, {})
        ready = table.settle(offer, {"F-35G": 1})
        for swapped in ({"Buggy": 1}, {"F-35G": 1, "Buggy": 1}, {}):
            with self.subTest(swapped=swapped):
                window = TradeWindow(offer, swapped)
                self.assertFalse(table.bot.confirm(ready.revision, window))
                back = TradeWindow(offer, {"F-35G": 1})
                self.assertFalse(table.bot.confirm(ready.revision, back))

    def test_another_item_first_is_waited_for(self):
        table = Table()
        offer = opened(table).give
        table.settle(offer, {})
        step = table.settle(offer, {"Abrams": 1})
        self.assertEqual(
            (step.command, step.reason), (Command.WAIT, Reason.WAITING_FOR_ITEM)
        )
        step = table.settle(offer, {"Abrams": 1, "F-35G": 1})
        self.assertIs(step.command, Command.READY)

    def test_item_timeout(self):
        table = Table()
        offer = opened(table).give
        table.settle(offer, {})
        table.clock.advance(91)
        step = table.bot.update(TradeWindow(offer, {}))
        self.assertEqual(step.reason, Reason.TIMEOUT)

    def test_another_wishlist_item_means_a_new_offer(self):
        table = Table(wishlist={"F-35G": 1, "Jet": 1})
        offer = opened(table, NO_JET).give
        table.settle(offer, {})
        old = table.settle(offer, {"F-35G": 1})
        self.assertIs(old.command, Command.READY)
        step = table.settle(offer, {"Jet": 1})
        self.assertEqual((step.command, step.targets), (Command.PLACE, ("Jet",)))
        self.assertFalse(
            table.bot.confirm(old.revision, TradeWindow(offer, {"F-35G": 1}))
        )
        self.assertNotIn("Jet", step.give)

    def test_several_wishlist_items_are_added_up(self):
        table = Table(wishlist={"F-35G": 1, "Jet": 1})
        offer = opened(table, NO_JET).give
        step = table.settle(offer, {"F-35G": 1, "Jet": 1})
        self.assertIs(step.command, Command.PLACE)
        self.assertGreater(table.value(step.give), 5000)
        self.assertLessEqual(table.value(step.give), 7000)

    def test_test_mode_never_presses_ready(self):
        table = Table(test_mode=True)
        offer = opened(table).give
        table.settle(offer, {})
        step = table.settle(offer, {"F-35G": 1})
        self.assertEqual((step.command, step.reason), (Command.WAIT, Reason.TEST_MODE))
        self.assertFalse(
            table.bot.confirm(step.revision, TradeWindow(offer, {"F-35G": 1}))
        )
        self.assertIn("accept", [record["action"] for record in table.records])

    def test_a_step_turns_into_json(self):
        table = Table()
        offer = opened(table).give
        table.settle(offer, {})
        step = json.loads(json.dumps(asdict(table.settle(offer, {"F-35G": 1}))))
        self.assertEqual(
            (step["command"], step["decision"]["action"]), ("ready", "accept")
        )

    def test_log_has_what_is_needed_to_find_bugs(self):
        table = Table()
        offer = opened(table).give
        table.settle(offer, {})
        table.settle(offer, {"F-35G": 1})
        verdict = next(r for r in table.records if r["event"] == "verdict")
        self.assertEqual(
            (verdict["player"], verdict["receive"], verdict["received"]),
            ("Rival", {"F-35G": 1}, 5000),
        )
        for key in ("give", "given", "reason", "attempt"):
            self.assertIsNotNone(verdict[key], key)


class Copies(unittest.TestCase):
    def start(self):
        table = Table(pay_for_extra_copies=True)
        offer = opened(table).give
        table.settle(offer, {})
        return table, offer

    def test_every_copy_raises_the_offer(self):
        table, one = self.start()
        step = table.settle(one, {"F-35G": 2})
        self.assertIs(step.command, Command.PLACE, step.reason)
        self.assertGreaterEqual(table.value(step.give), 10000 / 1.15)
        self.assertLessEqual(table.value(step.give), 10000)
        ready = table.settle(step.give, {"F-35G": 2})
        self.assertEqual(
            (ready.command, ready.decision.trade.received), (Command.READY, 10000)
        )

    def test_more_copies_than_you_can_pay_for_are_declined(self):
        table, one = self.start()
        step = table.settle(one, {"F-35G": 4})
        self.assertEqual(
            (step.command, step.reason), (Command.DECLINE, Reason.NOT_ENOUGH)
        )

    def test_taking_back_an_extra_copy_is_not_a_refusal(self):
        table, one = self.start()
        two = table.settle(one, {"F-35G": 2}).give
        table.settle(two, {"F-35G": 2})
        step = table.settle(two, {"F-35G": 1})
        self.assertEqual((step.command, step.give), (Command.PLACE, one))
        self.assertNotIn("refusal", [r["event"] for r in table.records])


class Incoming(unittest.TestCase):
    """The other player asked for the trade."""

    def asked(self):
        table = Table(auto_incoming=False)
        self.assertIs(table.bot.open("Ann", INVENTORY).command, Command.WAIT)
        return table

    def test_options_are_shown_and_nothing_is_done(self):
        step = self.asked().settle({}, {"F-35G": 1})
        self.assertEqual((step.command, step.give), (Command.ADVISE, {}))
        self.assertEqual(len({frozenset(o.give.items()) for o in step.options}), 3)
        for option in step.options:
            self.assertLessEqual(option.trade.given, 5000)

    def test_your_side_is_judged_but_never_confirmed(self):
        table = self.asked()
        mine = table.settle({}, {"F-35G": 1}).options[0].give
        step = table.settle(mine, {"F-35G": 1})
        self.assertEqual(
            (step.command, step.decision.action), (Command.ADVISE, Action.ACCEPT)
        )
        window = TradeWindow(mine, {"F-35G": 1})
        self.assertFalse(table.bot.confirm(step.revision, window))

    def test_anything_but_junk_counts_with_every_copy(self):
        step = self.asked().settle({}, {"Jet": 3})
        self.assertEqual(step.options[0].trade.received, 6000)

    def test_junk_gets_no_options_and_no_decline(self):
        table = self.asked()
        step = table.settle({}, {"Scrap": 5})
        self.assertEqual(
            (step.command, step.reason, step.options),
            (Command.ADVISE, Reason.JUNK_ITEM, ()),
        )
        table.clock.advance(3600)
        step = table.bot.update(TradeWindow({}, {"Scrap": 5}))
        self.assertIs(step.command, Command.ADVISE)

    def test_site_down_never_declines(self):
        table = self.asked()
        table.site.down = True
        commands = {table.settle({}, {"Jet": 1}).command for _ in range(5)}
        self.assertEqual(commands, {Command.WAIT})


class Profit(unittest.TestCase):
    def test_the_offer_never_costs_more_than_it_brings(self):
        table = Table()
        step = opened(table, {"Abrams": 1, "Jet": 1, "Truck": 1})
        self.assertLessEqual(table.value(step.give), 5000)

    def test_an_even_swap_is_enough(self):
        table = Table(rules={"start_profit_percent": 0})
        offer = opened(table, {"Abrams": 1, "Jet": 1}).give
        table.settle(offer, {})
        self.assertIs(table.settle(offer, {"F-35G": 1}).command, Command.READY)

    def test_a_price_drop_turns_into_a_smaller_offer(self):
        table = Table()
        offer = opened(table).give
        table.settle(offer, {})
        table.site.items["f-35g"]["community_price"] = "3000"
        table.clock.advance(61)
        step = table.settle(offer, {"F-35G": 1})
        self.assertIs(step.command, Command.PLACE, step.reason)
        self.assertLessEqual(table.value(step.give), 3000)


class Reviews(unittest.TestCase):
    def cheapened(self):
        """An offer is in place, then the price of the target falls."""
        table = Table()
        offer = opened(table).give
        table.settle(offer, {})
        table.site.items["f-35g"]["community_price"] = "3000"
        table.clock.advance(61)
        return table, offer

    def test_unknown_item_needs_a_person(self):
        table, offer = self.cheapened()
        step = table.settle(offer, {"F-35G": 1, "F-35": 1})
        self.assertEqual(
            (step.command, step.reason), (Command.ASK_USER, Reason.UNKNOWN_ITEM)
        )
        self.assertFalse(
            table.bot.confirm(
                step.revision, TradeWindow(offer, {"F-35G": 1, "F-35": 1})
            )
        )
        table.clock.advance(61)
        step = table.bot.update(TradeWindow(offer, {"F-35G": 1, "F-35": 1}))
        self.assertEqual(
            (step.command, step.reason), (Command.DECLINE, Reason.REVIEW_TIMEOUT)
        )

    def test_the_user_may_accept_a_review(self):
        table, offer = self.cheapened()
        asked = table.settle(offer, {"F-35G": 1, "Ghost": 1})
        self.assertEqual(asked.reason, Reason.UNPRICED_ITEM)
        self.assertEqual(
            table.bot.review(asked.revision - 1, True).reason, Reason.OUTDATED
        )
        self.assertIs(table.bot.review(asked.revision, True).command, Command.READY)

    def test_stale_price_is_never_accepted_by_itself(self):
        table = Table()
        offer = opened(table).give
        table.settle(offer, {})
        table.clock.advance(3601)
        table.site.down = True
        table.bot._trade.since = table.bot._trade.opened = table.clock()
        step = table.settle(offer, {"F-35G": 1})
        self.assertEqual(
            (step.command, step.reason), (Command.ASK_USER, Reason.STALE_PRICE)
        )

    def test_site_down_retries_then_declines(self):
        table = Table()
        table.site.down = True
        step = table.bot.open("Rival", INVENTORY, "F-35G")
        self.assertEqual(step.reason, Reason.PRICES_UNAVAILABLE)
        window = TradeWindow()
        steps = [table.bot.update(window)]
        for _ in range(3):
            table.clock.advance(3)
            steps.append(table.bot.update(window))
        self.assertNotIn(Command.READY, [s.command for s in steps])
        self.assertIn(Command.DECLINE, [s.command for s in steps])


class Afterwards(unittest.TestCase):
    def test_finished_trade_updates_the_wishlist(self):
        table = Table(wishlist={"F-35G": 1, "Jet": 3})
        offer = opened(table).give
        table.settle(offer, {})
        table.settle(offer, {"F-35G": 1})
        left = table.bot.finish({**INVENTORY, "F-35G": 1})
        self.assertEqual(list(left), ["Jet"])
        step = table.bot.open("Ann", {"F-35G": 1, "Abrams": 2}, "Jet")
        self.assertNotIn("F-35G", step.give)


if __name__ == "__main__":
    unittest.main()
