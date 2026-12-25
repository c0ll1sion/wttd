from .methods import DecisionMethods, QuoteMethods


class WttdClient(DecisionMethods, QuoteMethods):
    """
    Read-only client for `wttd.trade <https://wttd.trade>`_.

    Use it as a context manager, or call :meth:`close` when done. One instance
    can be shared between threads; its requests are sent one at a time.

    ======================== =========================================
    Method                   What it does
    ======================== =========================================
    :meth:`search`           Search items by name or description
    :meth:`find`             Get one item by its exact name
    :meth:`top_items`        Five most expensive items
    :meth:`worth_at_most`    Items of the same value or cheaper
    :meth:`worth_at_least`   Items of the same value or dearer
    :meth:`price_history`    Price history of one item
    :meth:`recent_updates`   Recently repriced items
    :meth:`watch_updates`    Follow price changes as they happen
    :meth:`evaluate_trade`   Judge a trade like the website does
    :meth:`decide_trade`     Accept or decline under your own rules
    :meth:`suggest_offer`    Pick what to offer from your inventory
    :meth:`quote`            Quote from the home page
    ======================== =========================================

    **Usage**

    .. code-block:: python

        from wttd import WttdClient

        with WttdClient(user_agent="MyBot/1.0") as wttd:
            item = wttd.find("Gold Rush")
            print(f"{item.name}: {item.raw_value} medals")
    """
