# TradeBot.offers

Lists a few other offers with their profit, without changing anything.

```py
bot.offers() -> Step
```

**Returns** a [`Step`](../types.md#step): `wait` with up to three decisions in `options`, or
with the reason `no_more_offers`. With `auto_incoming` off it is the usual `advise`.

## Example

```python
from wttd import BotSettings, PriceBook, TradeBot, WttdClient

settings = BotSettings.create(wishlist={"F-35G Lightning II": 1})
inventory = {"B-1R Regional": 1, "Ekranoplan": 1, "Leopard 2A-RC": 2, "LAV-AD": 3}

with WttdClient() as wttd:
    bot = TradeBot(PriceBook(wttd), settings)
    step = bot.open("Bob", inventory, target="F-35G Lightning II")
    print("now:", step.give, step.decision.trade.profit)
    for option in bot.offers().options:
        print("or:", option.give, option.trade.profit)
    step = bot.another_offer(0)
    print(step.command, step.give)
```

```text
now: {'B-1R Regional': 1, 'Leopard 2A-RC': 1, 'LAV-AD': 1} 626
or: {'Ekranoplan': 1, 'Leopard 2A-RC': 1} 500
or: {'B-1R Regional': 1, 'LAV-AD': 3} 578
or: {'Ekranoplan': 1, 'LAV-AD': 2} 452
place {'Ekranoplan': 1, 'Leopard 2A-RC': 1}
```

## Notes

- Give the number of the chosen option to [`another_offer`](another_offer.md).
- The list is good until the window changes.
