from enum import StrEnum


class Action(StrEnum):
    """
    What to do with a trade offer.

    **Usage**

    .. code-block:: python

        from wttd import Action, WttdClient

        with WttdClient() as wttd:
            decision = wttd.decide_trade({"Gold Rush": 1}, {"BTR-80": 1})
            if decision.action is Action.ACCEPT:
                print("Accept")
    """

    ACCEPT = "accept"
    """The offer meets every rule."""
    DECLINE = "decline"
    """The offer breaks a rule."""
    REVIEW = "review"
    """A price is missing or the trade is doubtful, so a person decides."""
    OFFER = "offer"
    """Put :attr:`~wttd.Decision.give` into the trade; from ``suggest_offer``."""
