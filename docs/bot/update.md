# TradeBot.update

Reports what the trade window shows and gets the next step.

```py
bot.update(window: TradeWindow) -> Step
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `window` | `TradeWindow` | Yes | Both [sides](../types.md#tradewindow) as they are now |

**Returns** a [`Step`](../types.md#step). See
[what your script does](README.md#what-your-script-does).

Call it on every change **and about twice a second**: that is how the bot notices that the
window is quiet or that time is up.

## Examples

A trade they started: they put in an item from your wishlist, the bot answers with an
offer.

```python
from wttd import BotSettings, PriceBook, TradeBot, TradeWindow, WttdClient

settings = BotSettings.create(wishlist={"Bob Semple": 1}, settle_time=0)

with WttdClient() as wttd:
    bot = TradeBot(PriceBook(wttd), settings)
    bot.open("Ann", {"BTR-80": 5})
    step = bot.update(TradeWindow(receive={"Bob Semple": 1}))
    print(step.command, step.give)
    step = bot.update(TradeWindow(give=step.give, receive={"Bob Semple": 1}))
    print(step.command, step.reason)
```

```text
place {'BTR-80': 3}
ready ok
```

Only advice for trades they start:

```python
from wttd import BotSettings, PriceBook, TradeBot, TradeWindow, WttdClient

settings = BotSettings.create(auto_incoming=False, settle_time=0)

with WttdClient() as wttd:
    bot = TradeBot(PriceBook(wttd), settings)
    bot.open("Ann", {"BTR-80": 5, "LAV-AD": 1})
    step = bot.update(TradeWindow(receive={"Bob Semple": 1}))
    print(step.command)
    for option in step.options:
        print(option.give, option.trade.profit)
```

```text
advise
{'BTR-80': 3} 47
{'BTR-80': 2} 97
```

## Notes

- A changed window is judged after `settle_time` seconds of quiet.
- Any change cancels an earlier `ready`. `step.revision` tells the versions apart.
- If you change your side by hand after the bot has filled it, the bot leaves it alone. It
  presses ready if the trade is good as it stands, and otherwise waits with the reason
  `user_offer`. [`another_offer`](another_offer.md) gives the side back to the bot.
- A trade that keeps changing is declined after 5 minutes.
- If it is not called for 30 seconds, the next [`choose`](choose.md) drops the trade.
