from collections.abc import Mapping
from dataclasses import dataclass, field

from ..enums import Action, Reason
from .trade import TradeResult


@dataclass(frozen=True, slots=True, kw_only=True)
class Decision:
    """
    Answer to a trade offer, returned by :meth:`~wttd.WttdClient.decide_trade`
    and :meth:`~wttd.WttdClient.suggest_offer`.

    **Usage**

    .. code-block:: python

        from wttd import WttdClient

        with WttdClient() as wttd:
            decision = wttd.decide_trade({"Gold Rush": 1}, {"BTR-80": 1})
            print(decision.action, decision.reason, decision.required_percent)
    """

    action: Action
    """What to do with the offer."""
    reason: Reason
    """The rule that settled it."""
    items: tuple[str, ...] = ()
    """Names of the items the reason is about, if it is about items."""
    suggestions: tuple[str, ...] = ()
    """Similar names, for an unknown item."""
    trade: TradeResult | None = None
    """Totals and verdict; ``None`` if the offer was refused before pricing."""
    required_percent: float | None = None
    """Profit the rules asked for; ``None`` if it was not needed."""
    give_demand: float | None = None
    """Demand of what you give, weighted by value."""
    receive_demand: float | None = None
    """Demand of what you receive, weighted by value."""
    give: Mapping[str, int] = field(default_factory=dict, hash=False)
    """Items to put into the trade, for :attr:`~wttd.Action.OFFER`."""
    give_medals: int = 0
    """Medals to put in with them."""
    skipped: tuple[str, ...] = ()
    """Inventory names that could not be used: unknown or without a price."""
