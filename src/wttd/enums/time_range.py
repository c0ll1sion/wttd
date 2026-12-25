from enum import StrEnum


class TimeRange(StrEnum):
    """
    Period covered by a price history request.

    **Usage**

    .. code-block:: python

        from wttd import TimeRange, WttdClient

        with WttdClient() as wttd:
            points = wttd.price_history("Gold Rush", TimeRange.FIVE_DAYS)
            print(len(points))
    """

    TODAY = "today"
    """Today."""
    FIVE_DAYS = "5days"
    """The last 5 days."""
    MONTH = "30days"
    """The last 30 days."""
    YEAR = "year"
    """The current year."""
    ALL = "alltime"
    """The whole recorded history."""
