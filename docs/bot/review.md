# TradeBot.review

Passes the user's answer to an `ask_user` step.

```py
bot.review(revision: int, accept: bool) -> Step
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `revision` | `int` | Yes | `step.revision` of the step that asked |
| `accept` | `bool` | Yes | Whether to take the trade |

**Returns** a [`Step`](../types.md#step): `ready`, `decline`, or `wait` with the reason
`outdated` if the window has changed since. `idle` means that the trade is now in the
user's hands, because the bot has no offer of its own in the window.

## Example

With `allow_review` the bot asks about a suspiciously good trade:

```python
from wttd import BotSettings, PriceBook, TradeBot, TradeWindow, WttdClient

settings = BotSettings.create(
    wishlist={"Bob Semple": 1},
    max_profit_percent=100,
    allow_review=True,
    settle_time=0,
)

with WttdClient() as wttd:
    bot = TradeBot(PriceBook(wttd), settings)
    mine = bot.open("Bob", {"BTR-80": 5}, target="Bob Semple").give
    window = TradeWindow(give=mine, receive={"Bob Semple": 1, "TO-55": 1})
    step = bot.update(window)
    print(step.command, step.reason)
    print(bot.review(step.revision, accept=True).command)
```

```text
ask_user profit_too_high
ready
```

## Notes

- Without an answer the bot declines after a minute.
- [`confirm`](confirm.md) is still needed after `ready`.
