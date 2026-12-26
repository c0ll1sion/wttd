# TradeBot.configure

Changes the settings without a restart.

```py
bot.configure(settings: BotSettings) -> None
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `settings` | `BotSettings` | Yes | The new [settings](../settings.md) |

## Example

```python
from wttd import BotSettings, PriceBook, TradeBot, WttdClient

with WttdClient() as wttd:
    bot = TradeBot(PriceBook(wttd))
    bot.configure(BotSettings.create("collector", wishlist={"TO-55": 1}))
    print(list(bot.wishlist))
```

```text
['TO-55']
```

## Notes

- Cooldowns, refusals, what was already acquired and the session's loss are kept.
- A trade that is open goes on with its old rules. Timeouts and switches such as
  `test_mode` change at once.
