from ...types import Item, Offer, TradeResult
from ...utils import appraise, check_offer
from .items import ItemMethods


class TradeMethods(ItemMethods):
    """Methods that evaluate trades."""

    def evaluate_trade(
        self,
        give: Offer,
        receive: Offer,
        *,
        give_medals: int = 0,
        receive_medals: int = 0,
    ) -> TradeResult:
        """
        Evaluate a trade the same way the website's calculator does.

        Each side is worth the value of its items times their quantities, plus
        the added medals after the website's 10% tax.

        :param give: What you hand over, as ``{item: quantity}``. A key is an
            :class:`~wttd.Item` or an exact name.
        :param receive: What you get, in the same form.
        :param give_medals: Medals you add to your side.
        :param receive_medals: Medals added to the other side.
        :return: Both totals, with the profit and the verdict.
        :raises ItemNotFoundError: If a name matches no item.
        :raises UnpricedItemError: If an item has no price.
        :raises ValueError: If a quantity is below 1 or medals are negative.
            Checked before any request is sent.

        **Usage**

        .. code-block:: python

            from wttd import WttdClient

            with WttdClient() as wttd:
                result = wttd.evaluate_trade(
                    give={"Gold Rush": 2},
                    receive={"BTR-80": 1},
                    receive_medals=30,
                )
                print(f"{result.given} -> {result.received}: {result.verdict}")
                if result.profit > 0:
                    print("Accept")
        """
        # Reject impossible offers before spending requests on name lookups.
        check_offer(give.values(), give_medals)
        check_offer(receive.values(), receive_medals)
        return TradeResult(
            given=appraise(self._resolve_offer(give), give_medals),
            received=appraise(self._resolve_offer(receive), receive_medals),
        )

    def _resolve_offer(self, offer: Offer) -> list[tuple[Item, int]]:
        # Pairs, not a dict: two spellings of one name must both be counted.
        return [(self._resolve(ref), quantity) for ref, quantity in offer.items()]
