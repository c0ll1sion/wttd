# TradeBot.another_offer

Replaces your offer with a different one that is just as acceptable.

```py
bot.another_offer(option: int | None = None) -> Step
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `option` | `int` | No | Which of the `options` of [`offers`](offers.md) to take, counting from 0. Leave it out and the bot picks |

**Returns** a [`Step`](../types.md#step): `place` with the new offer, and its profit in
`decision`. `wait` with the reason `no_more_offers` means that there is none and the last
one stays, with `outdated` that the window has changed since `offers`. With `auto_incoming`
off it is `advise` with other options.

## Example

```python
from wttd import BotSettings, PriceBook, TradeBot, WttdClient

settings = BotSettings.create(wishlist={"F-35G Lightning II": 1})
inventory = {"B-1R Regional": 1, "Ekranoplan": 1, "Leopard 2A-RC": 2, "LAV-AD": 3}

with WttdClient() as wttd:
    bot = TradeBot(PriceBook(wttd), settings)
    step = bot.open("Bob", inventory, target="F-35G Lightning II")
    print(step.give, step.decision.trade.profit)
    step = bot.another_offer()
    print(step.command, step.give, step.decision.trade.profit)
```

```text
{'B-1R Regional': 1, 'Leopard 2A-RC': 1, 'LAV-AD': 1} 626
place {'Ekranoplan': 1, 'Leopard 2A-RC': 1} 500
```

## Notes

- The new offer may be worth more or less than the last one, but it follows the same rules.
- It prefers different items to another number of the same ones.
- An offer already made in this trade is not repeated, unless the other side changes.
- If you changed your side by hand, this gives it back to the bot.
