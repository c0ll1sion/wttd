# TradeBot.choose

Picks whom to send a trade request, and for which item.

```py
bot.choose(
    players: Mapping[str, Mapping[str, int]],
    inventory: Mapping[str, int],
    *,
    medals: int = 0,
) -> Step
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `players` | mapping | Yes | What every player on the server owns: `{player: {item: quantity}}` |
| `inventory` | mapping | Yes | Everything you own |
| `medals` | `int` | No | Medals you have, needed with `medal_percent` |

**Returns** a [`Step`](../types.md#step): `request` with `player` and `targets`, or `idle`.

| `idle` reason | Meaning |
|---|---|
| `nothing_wanted` | Nobody has something you want and can pay for |
| `cooldown` | The last request was less than 10 seconds ago |
| `busy` | A trade is open |
| `prices_unavailable` | The website does not answer |

## Example

```python
from wttd import BotSettings, PriceBook, TradeBot, Wish, WttdClient

settings = BotSettings.create(
    wishlist={"F-35G Lightning II": 1, "Bob Semple": Wish(priority=5)}
)
players = {"Ann": {"F-35G Lightning II": 1}, "Bob": {"Bob Semple": 2}}

with WttdClient() as wttd:
    bot = TradeBot(PriceBook(wttd), settings)
    step = bot.choose(players, {"Ekranoplan": 1, "LAV-AD": 3, "BTR-80": 4})
    print(step.command, step.player, step.targets)
```

```text
request Bob ('Bob Semple',)
```

## Notes

- Order: the highest `priority`, then the most valuable item, then the player asked least
  recently.
- A player is left alone for `player_cooldown` seconds after a request or a failed trade.
- After `max_refusals` refusals in a row a player is not asked for that item for an hour.
- With `just_profit`, if no wish is in reach, the item with the highest demand that makes
  a profit is picked.
- If it finds nobody for a long time, let your script change the server.
