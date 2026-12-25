from enum import StrEnum


class Verdict(StrEnum):
    """
    Label the trade calculator gives to a trade.

    The values are the website's own wording, so a verdict can be shown to users
    as it is.

    **Usage**

    .. code-block:: python

        from wttd import TradeResult, Verdict

        result = TradeResult(given=100, received=90)
        if result.verdict in (Verdict.LOSS, Verdict.BIG_LOSS, Verdict.HUGE_LOSS):
            print(f"Decline: {result.verdict}")
    """

    INCOMPLETE = "Waiting..."
    """One side is worth nothing."""
    JACKPOT = "stop the cap."
    """Profit of 1500% or more."""
    HUGE_PROFIT = "WHAT!"
    """Profit of 300% or more."""
    BIG_PROFIT = "Nice!"
    """Profit of 85% or more."""
    PROFIT = "Profit"
    """Any smaller profit."""
    FAIR = "Fair Trade"
    """Even, or a loss of at most 5% of what you give."""
    LOSS = "Loss"
    """A loss milder than the two below."""
    BIG_LOSS = "yeah.. no lmao."
    """Loss of 85% or more of what you receive."""
    HUGE_LOSS = "are you serious."
    """Loss of 150% or more of what you receive."""
