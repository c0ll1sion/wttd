from enum import StrEnum


class Profile(StrEnum):
    """
    Ready-made settings for a way of trading, for
    :meth:`~wttd.BotSettings.create`.

    **Usage**

    .. code-block:: python

        from wttd import BotSettings, Profile

        settings = BotSettings.create(Profile.COLLECTOR, wishlist={"BTR-80": 1})
    """

    BALANCED = "balanced"
    """The defaults: any trade without a loss."""
    CAREFUL = "careful"
    """Wants a profit, minds demand and asks you when a price looks odd."""
    COLLECTOR = "collector"
    """Gets wishlist items sooner, for a small loss if it has to."""
    FLIPPER = "flipper"
    """Trades anything that makes money, with or without a wishlist."""
