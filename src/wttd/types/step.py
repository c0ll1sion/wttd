from collections.abc import Mapping
from dataclasses import dataclass, field

from ..enums import Command, Reason
from .decision import Decision
from .view import TradeView


@dataclass(frozen=True, slots=True, kw_only=True)
class Step:
    """
    The next thing to do, returned by :class:`~wttd.TradeBot`.

    **Usage**

    .. code-block:: python

        from wttd import PriceBook, TradeBot, TradeWindow, WttdClient

        with WttdClient() as wttd:
            bot = TradeBot(PriceBook(wttd))
            step = bot.update(TradeWindow())
            print(step.command, step.reason)
    """

    command: Command
    """What to do."""
    reason: Reason
    """Why."""
    trade_id: str | None = None
    """The trade this step belongs to."""
    revision: int = 0
    """Version of the window; older answers are ignored."""
    player: str | None = None
    """The other player."""
    targets: tuple[str, ...] = ()
    """Items the trade is about."""
    give: Mapping[str, int] = field(default_factory=dict, hash=False)
    """Items to place, for :attr:`~wttd.Command.PLACE`."""
    give_medals: int = 0
    """Medals to place with them."""
    decision: Decision | None = None
    """
    The judgement behind the step, ``None`` from a change of the window until it
    is judged again. For :attr:`~wttd.Command.PLACE` it is about the offer to
    place. For
    :attr:`~wttd.Command.ADVISE` it is about your side as it stands, or, with
    your side empty, why there are no options.
    """
    options: tuple[Decision, ...] = ()
    """
    What you could give, for :attr:`~wttd.Command.ADVISE` and
    :meth:`~wttd.TradeBot.offers`.
    """
    view: TradeView | None = None
    """What the window holds and is worth right now, while a trade is open."""
