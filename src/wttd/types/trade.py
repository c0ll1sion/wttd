import math
from dataclasses import dataclass, field

from ..enums import Verdict

_PROFIT_TIERS = (
    (1500, Verdict.JACKPOT),
    (300, Verdict.HUGE_PROFIT),
    (85, Verdict.BIG_PROFIT),
)
_LOSS_TIERS = ((150, Verdict.HUGE_LOSS), (85, Verdict.BIG_LOSS))
_FAIR_LOSS_LIMIT = -5


def _round(medals: float) -> int:
    # JavaScript's Math.round, which rounds halves up.
    return math.floor(medals + 0.5)


@dataclass(frozen=True, slots=True, init=False)
class TradeResult:
    """
    Both sides of a trade in medals, from the point of view of the giver.

    Returned by :meth:`~wttd.WttdClient.evaluate_trade`, and can also be built
    from two totals directly. All numbers are whole medals, rounded as on the
    website: the profit is taken from the exact totals before rounding, so with
    range prices it can differ by one from ``result.received - result.given``.

    :param given: Exact total of what you hand over.
    :param received: Exact total of what you get.

    **Usage**

    .. code-block:: python

        from wttd import TradeResult

        result = TradeResult(given=90, received=80)
        print(result.profit)  # -10
        print(f"{result.profit_percent:.1f}%")  # -11.1%
        print(result.verdict)  # Loss
    """

    given: int
    """Total value of what you hand over."""
    received: int
    """Total value of what you get."""
    profit: int = field(init=False)
    """What you get minus what you give; negative for a loss."""

    def __init__(self, given: float, received: float) -> None:
        object.__setattr__(self, "given", _round(given))
        object.__setattr__(self, "received", _round(received))
        object.__setattr__(self, "profit", _round(received - given))

    @property
    def profit_percent(self) -> float | None:
        """Profit as a percentage of :attr:`given`, ``None`` if nothing is given."""
        return self.profit / self.given * 100 if self.given else None

    @property
    def verdict(self) -> Verdict:
        """The label the website's calculator would show."""
        if not self.given or not self.received:
            return Verdict.INCOMPLETE
        gain = self.profit / self.given * 100
        if gain > 0:
            return next(
                (v for floor, v in _PROFIT_TIERS if gain >= floor), Verdict.PROFIT
            )
        if gain >= _FAIR_LOSS_LIMIT:
            return Verdict.FAIR
        # The website measures how bad a loss is against what is received.
        loss = 100 * abs(self.profit / self.received)
        return next((v for floor, v in _LOSS_TIERS if loss >= floor), Verdict.LOSS)
