from enum import StrEnum


class Currency(StrEnum):
    """
    Currency used to rank the most expensive items.

    **Usage**

    .. code-block:: python

        from wttd import Currency, WttdClient

        with WttdClient() as wttd:
            for item in wttd.top_items(by=Currency.ROBUX):
                print(item.name, item.robux_price)
    """

    MEDALS = "medals"
    """Community price in medals."""
    ROBUX = "robux"
    """Price in Robux."""
