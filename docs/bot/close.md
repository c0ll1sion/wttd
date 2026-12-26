# TradeBot.close

Forgets the trade: the other player left or declined.

```py
bot.close() -> None
```

No parameters. It does nothing if no trade is open.

## Example

```python
from wttd import BotSettings, PriceBook, TradeBot, WttdClient

settings = BotSettings.create(wishlist={"Bob Semple": 1})

with WttdClient() as wttd:
    bot = TradeBot(PriceBook(wttd), settings)
    bot.open("Bob", {"BTR-80": 5}, target="Bob Semple")
    bot.close()
    print(bot.trade_id)
```

```text
None
```

## Notes

- The player is left alone for `player_cooldown` seconds.
- If your offer was already in the window, this counts as a refusal of it.
- After a trade that went through, call [`finish`](finish.md) instead.
