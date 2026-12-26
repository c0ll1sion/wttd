# TradeBot.confirm

Checks the window and the prices once more, right before you press ready.

```py
bot.confirm(revision: int, window: TradeWindow) -> bool
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `revision` | `int` | Yes | `step.revision` of the `ready` step |
| `window` | `TradeWindow` | Yes | What the window shows at this moment |

**Returns** `True` only if nothing changed since the approval and the trade still passes at
current prices.

## Example

The other side swaps the item at the last moment:

```python
from wttd import BotSettings, PriceBook, TradeBot, TradeWindow, WttdClient

settings = BotSettings.create(wishlist={"Bob Semple": 1}, settle_time=0)

with WttdClient() as wttd:
    bot = TradeBot(PriceBook(wttd), settings)
    mine = bot.open("Bob", {"BTR-80": 5}, target="Bob Semple").give
    good = TradeWindow(give=mine, receive={"Bob Semple": 1})
    step = bot.update(good)
    print(step.command, bot.confirm(step.revision, good))

    swapped = TradeWindow(give=mine, receive={"Money": 1})
    print(bot.confirm(step.revision, swapped))
```

```text
ready True
False
```

## Notes

- Call it before ready and again before any final confirmation of the game.
- After `False`, go on with [`update`](update.md).
- Prices older than a minute are fetched again.
- In `test_mode` it always returns `False`.
