from enum import StrEnum


class Command(StrEnum):
    """
    What the trading script should do next, from :class:`~wttd.TradeBot`.

    Only :attr:`READY` allows pressing ready. Treat anything unexpected as
    :attr:`WAIT`.

    **Usage**

    .. code-block:: python

        from wttd import Command, PriceBook, TradeBot, WttdClient

        with WttdClient() as wttd:
            bot = TradeBot(PriceBook(wttd))
            step = bot.choose({"SomePlayer": {"BTR-80": 1}}, {"Money": 3})
            if step.command is Command.REQUEST:
                print("Send a trade request to", step.player)
    """

    REQUEST = "request"
    """Send a trade request to :attr:`~wttd.Step.player`."""
    PLACE = "place"
    """Make your side exactly :attr:`~wttd.Step.give`."""
    WAIT = "wait"
    """Do nothing and report the window again shortly."""
    READY = "ready"
    """Confirm with :meth:`~wttd.TradeBot.confirm`, then press ready."""
    ASK_USER = "ask_user"
    """Tell the user and pass the answer to :meth:`~wttd.TradeBot.review`."""
    ADVISE = "advise"
    """
    Show the user :attr:`~wttd.Step.options` and the verdict, and leave every
    move to them. Only for trades you were asked into.
    """
    DECLINE = "decline"
    """Decline the trade."""
    IDLE = "idle"
    """There is no trade to act on."""
