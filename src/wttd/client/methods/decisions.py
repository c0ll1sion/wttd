from collections.abc import Sequence

from ...enums import TimeRange
from ...trading.judge import Judge
from ...types import Decision, Offer, TradeRules
from .prices import PriceMethods
from .trades import TradeMethods


class DecisionMethods(TradeMethods, PriceMethods):
    """Methods that say whether to take a trade, and what to put into one."""

    def decide_trade(
        self,
        give: Offer,
        receive: Offer,
        *,
        give_medals: int = 0,
        receive_medals: int = 0,
        rules: TradeRules | None = None,
        inventory: Offer | None = None,
    ) -> Decision:
        """
        Say whether to accept a trade offer under your own rules.

        An unknown name or an item without a price gives ``review``, never a
        value of 0, unless the trade pays without it. The method never acts in the game.

        :param give: What you hand over, as ``{item: quantity}``. A key is an
            :class:`~wttd.Item` or an exact name.
        :param receive: What you get, in the same form.
        :param give_medals: Medals you add to your side.
        :param receive_medals: Medals added to the other side.
        :param rules: Your settings; the defaults of :class:`~wttd.TradeRules`
            if omitted.
        :param inventory: Everything you own. With it, copies above ``reserve``
            and wishlist quantities may be given.
        :return: The action, the reason for it and the numbers behind it.
        :raises ValueError: If a quantity is below 1 or medals are negative.
        :raises WttdError: If the website cannot be asked. Do not treat this as
            an answer: neither accept nor decline, ask again.

        **Usage**

        .. code-block:: python

            from wttd import Action, TradeRules, WttdClient

            rules = TradeRules(min_profit_percent=5, keep=["Gold Rush"])
            with WttdClient() as wttd:
                decision = wttd.decide_trade(
                    give={"Gold Rush": 1},
                    receive={"BTR-80": 1},
                    rules=rules,
                )
                print(decision.action is Action.ACCEPT, decision.reason)
        """
        return self._judge().decide(
            give,
            receive,
            give_medals=give_medals,
            receive_medals=receive_medals,
            rules=rules,
            inventory=inventory,
        )

    def suggest_offer(
        self,
        inventory: Offer,
        receive: Offer,
        *,
        receive_medals: int = 0,
        rules: TradeRules | None = None,
        tried: Sequence[Offer] = (),
        medals: int = 0,
    ) -> Decision:
        """
        Pick what to offer from your inventory for the other side's items.

        The answer is the cheapest offer still worth making: it asks for at most
        ``rules.start_profit_percent`` profit, uses skins for a vehicle only
        when needed and gives duplicates before last copies. For up to 2% of
        what you receive more, it gives several copies instead of all different
        items. It never contains ``keep`` items, and of ``wishlist`` items only
        spare copies.

        :param inventory: Everything you own, as ``{item: quantity}``. A
            quantity of 0 is ignored.
        :param receive: What you want, in the same form.
        :param receive_medals: Medals added to the other side.
        :param rules: Your settings; the defaults of :class:`~wttd.TradeRules`
            if omitted.
        :param tried: Offers already made or shown. The next one is not among
            them.
        :param medals: Medals you have, used according to
            ``rules.medal_percent``.
        :return: :attr:`~wttd.Action.OFFER` with the items in ``give``, or a
            refusal with its reason.
        :raises ValueError: If a quantity is out of range.
        :raises WttdError: If the website cannot be asked.

        **Usage**

        .. code-block:: python

            from wttd import Action, WttdClient

            inventory = {"Gold Rush": 2, "BTR-80": 1, "Money": 5}
            with WttdClient() as wttd:
                plan = wttd.suggest_offer(inventory, receive={"Ice Lake": 1})
                if plan.action is Action.OFFER:
                    print("Put in:", plan.give)
        """
        return self._judge().suggest(
            inventory,
            receive,
            receive_medals=receive_medals,
            rules=rules,
            tried=tried,
            medals=medals,
        )

    def _judge(self) -> Judge:
        return Judge(self.find, lambda item: self.price_history(item, TimeRange.ALL))
