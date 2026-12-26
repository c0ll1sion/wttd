import difflib
import math
from dataclasses import dataclass, field, fields
from typing import Any, Self

from ..enums import Profile
from .rules import TradeRules

_TIMES = ("settle_time", "item_timeout", "ready_timeout", "player_cooldown")
_FLAGS = (
    "auto_incoming",
    "collect_vehicles",
    "pay_for_extra_copies",
    "pay_for_extras",
    "just_profit",
    "test_mode",
)
_RULES = {entry.name for entry in fields(TradeRules)}
_PROFILES: dict[Profile, dict[str, Any]] = {
    Profile.BALANCED: {},
    Profile.CAREFUL: {
        "min_profit_percent": 5.0,
        "use_demand": True,
        "split_penalty_percent": 2.0,
        "max_price_swing_percent": 40.0,
        "allow_review": True,
    },
    Profile.COLLECTOR: {
        "start_profit_percent": 5.0,
        "allow_loss": True,
        "raise_percent": 5.0,
    },
    Profile.FLIPPER: {
        "just_profit": True,
        "protect_top": 1,
        "min_profit_percent": 5.0,
        "start_profit_percent": 25.0,
    },
}


def _is_number(value: object) -> bool:
    return (
        isinstance(value, int | float)
        and not isinstance(value, bool)
        and 0 <= value < math.inf
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class BotSettings:
    """
    How :class:`~wttd.TradeBot` runs a trade. Times are in seconds.

    :param rules: What you trade and how you pay.
    :param auto_incoming: Trade by itself when the other player asked you. If
        ``False`` it only advises and you make every move.
    :param collect_vehicles: When the other player asked you, also offer for
        vehicles you do not own yet. The bot places every item, but it never
        presses ready in any trade: that is up to you.
    :param pay_for_extra_copies: Pay for every copy the other side puts in,
        beyond the number you want. Otherwise extras are only a bonus.
    :param pay_for_extras: When the other side puts in valuable items you did
        not wish for and does not accept your offer, make a fair one for them
        too. It needs ``just_profit_percent`` profit.
    :param protect_top: How many of your most valuable vehicles are given only
        for wished items, never for anything else. Spare copies are not
        protected. For a new vehicle under ``collect_vehicles`` they can be
        offered too, because you press ready yourself.
    :param just_profit: Also trade items you did not wish for, for profit.
    :param just_profit_percent: Profit such a trade needs.
    :param player_cooldown: How long a player is left alone after a request or a
        trade that came to nothing.
    :param max_refusals: After this many refusals in a row a player is not asked
        for that item for an hour.
    :param max_session_loss: The most to lose over the whole session, in medals,
        or ``None`` for no limit.
    :param test_mode: Judge and log everything, but never press ready.
    :param settle_time: Quiet time before a changed window is judged.
    :param item_timeout: How long placing items may take, on either side.
    :param ready_timeout: How long the other side may think after you are ready.
    :raises ValueError: If a setting has the wrong type or range.

    **Usage**

    .. code-block:: python

        from wttd import BotSettings, TradeRules

        settings = BotSettings(
            rules=TradeRules(wishlist={"BTR-80": 1}),
            test_mode=True,
        )
    """

    rules: TradeRules = field(default_factory=TradeRules)
    auto_incoming: bool = True
    collect_vehicles: bool = False
    pay_for_extra_copies: bool = False
    pay_for_extras: bool = True
    protect_top: int = 3
    just_profit: bool = False
    just_profit_percent: float = 10.0
    player_cooldown: float = 300.0
    max_refusals: int = 3
    max_session_loss: float | None = 1000.0
    test_mode: bool = False
    settle_time: float = 2.0
    item_timeout: float = 90.0
    ready_timeout: float = 120.0

    def __post_init__(self) -> None:
        for name in _FLAGS:
            if not isinstance(getattr(self, name), bool):
                raise ValueError(f"{name} must be true or false")
        if self.collect_vehicles and not self.auto_incoming:
            raise ValueError("collect_vehicles needs auto_incoming")
        for name in _TIMES:
            if not _is_number(getattr(self, name)):
                raise ValueError(f"{name} must be a number of seconds")
        if not _is_number(self.just_profit_percent):
            raise ValueError("just_profit_percent must be a number, 0 or more")
        if type(self.max_refusals) is not int or self.max_refusals < 1:
            raise ValueError("max_refusals must be a whole number, 1 or more")
        if type(self.protect_top) is not int or self.protect_top < 0:
            raise ValueError("protect_top must be a whole number, 0 or more")
        loss = self.max_session_loss
        if loss is not None and not _is_number(loss):
            raise ValueError("max_session_loss must be a number, 0 or more, or omitted")

    @classmethod
    def create(
        cls, profile: Profile | str = Profile.BALANCED, /, **settings: Any
    ) -> Self:
        """
        Build the settings from a profile and whatever you want to change.

        Settings of :class:`~wttd.TradeRules` and of this class go side by side.

        :param profile: Where to start from, also accepted by name.
        :param settings: Settings that differ from the profile.
        :return: The settings, ready for :class:`~wttd.TradeBot`.
        :raises ValueError: If the profile or a setting is unknown or invalid.

        **Usage**

        .. code-block:: python

            from wttd import BotSettings

            settings = BotSettings.create(
                "careful", wishlist={"BTR-80": 1}, keep=["Gold Rush"]
            )
            print(settings.rules.min_profit_percent)
        """
        profile = settings.pop("profile", profile)
        if profile not in list(Profile):
            raise ValueError(f"profile must be one of: {', '.join(Profile)}")
        own = {entry.name for entry in fields(cls)} - {"rules"}
        for name in settings:
            if name not in own | _RULES:
                close = difflib.get_close_matches(name, own | _RULES, n=1)
                hint = f"; did you mean {close[0]}?" if close else ""
                raise ValueError(f"unknown setting: {name}{hint}")
        values = {**_PROFILES[Profile(profile)], **settings}
        rules = {name: value for name, value in values.items() if name in _RULES}
        bot = {name: value for name, value in values.items() if name in own}
        return cls(rules=TradeRules(**rules), **bot)
