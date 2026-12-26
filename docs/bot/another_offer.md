# TradeBot.another_offer

Replaces your offer with a different one that is just as acceptable.

```py
bot.another_offer() -> Step
```

**Returns** a [`Step`](../types.md#step): `place` with the new offer, or `wait` with the
reason `no_more_offers` if there is none and the last one stays. With `auto_incoming` off
it is `advise` with other options.

## Example

```python
from wttd import BotSettings, PriceBook, TradeBot, WttdClient

settings = BotSettings.create(wishlist={"F-35G Lightning II": 1})
inventory = {"B-1R Regional": 1, "Ekranoplan": 1, "Leopard 2A-RC": 2, "LAV-AD": 3}

with WttdClient() as wttd:
    bot = TradeBot(PriceBook(wttd), settings)
    step = bot.open("Bob", inventory, target="F-35G Lightning II")
    print(step.give)
    step = bot.another_offer()
    print(step.command, step.give)
```

```text
{'B-1R Regional': 1, 'Leopard 2A-RC': 1, 'LAV-AD': 1}
place {'Ekranoplan': 1, 'Leopard 2A-RC': 1}
```

## Notes

- The new offer may be worth more or less than the last one, but it follows the same rules.
- It prefers different items to another number of the same ones.
- An offer already made in this trade is not repeated, unless the other side changes.
