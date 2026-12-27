# TradeBot.open

Starts a trade when its window opens.

```py
bot.open(
    player: str,
    inventory: Mapping[str, int],
    target: str | Sequence[str] | None = None,
    *,
    medals: int = 0,
) -> Step
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `player` | `str` | Yes | Name of the other player |
| `inventory` | mapping | Yes | Everything you own right now |
| `target` | `str` or names | No | What you asked for: `step.targets` of [`choose`](choose.md). Leave it out if they asked you |
| `medals` | `int` | No | Medals you have |

**Returns** a [`Step`](../types.md#step): `place` with your offer, `wait`, or `decline` if
you have nothing suitable to give.

**Raises** `ValueError` if `medals` is negative.

## Examples

You sent the request:

```python
from wttd import BotSettings, PriceBook, TradeBot, WttdClient

settings = BotSettings.create(wishlist={"Bob Semple": 1})

with WttdClient() as wttd:
    bot = TradeBot(PriceBook(wttd), settings)
    step = bot.open("Bob", {"BTR-80": 5, "LAV-AD": 1}, target="Bob Semple")
    print(step.command, step.give)
```

```text
place {'BTR-80': 3}
```

They sent the request, so the bot waits for their items first:

```python
from wttd import PriceBook, TradeBot, WttdClient

with WttdClient() as wttd:
    bot = TradeBot(PriceBook(wttd))
    step = bot.open("Ann", {"BTR-80": 5})
    print(step.command, step.reason)
```

```text
wait waiting_for_item
```

## Notes

- If this player refused an offer for the item within the last hour, the new offer gives
  `raise_percent` more, if your rules allow it.
- With the reason `loading_prices` the bot is still fetching prices. Go on with
  [`update`](update.md); the offer follows.
- Opening a trade with another player replaces the one that was open. The same player
  again answers `wait` with the reason `busy`.
