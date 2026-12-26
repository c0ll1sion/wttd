# TradeBot.finish

Records a trade that went through.

```py
bot.finish(inventory: Mapping[str, int]) -> dict[str, Wish]
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `inventory` | mapping | Yes | Everything you own after the trade |

**Returns** what is still wanted. Items you now have enough of are gone from it and stay
protected for the rest of the session.

## Example

```python
from wttd import BotSettings, PriceBook, TradeBot, WttdClient

settings = BotSettings.create(wishlist={"Bob Semple": 1, "TO-55": 1})

with WttdClient() as wttd:
    bot = TradeBot(PriceBook(wttd), settings)
    print(list(bot.finish({"Bob Semple": 1})))
```

```text
['TO-55']
```

## Notes

- A loss is added to `session_loss`. Once `max_session_loss` is used up, no trade at a
  loss is made.
- The player may be asked again at once, and earlier refusals are forgotten.
