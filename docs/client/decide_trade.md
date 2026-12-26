# decide_trade

Says whether to accept a trade under your own rules, and why.

```py
wttd.decide_trade(
    give: Mapping[Item | str, int],
    receive: Mapping[Item | str, int],
    *,
    give_medals: int = 0,
    receive_medals: int = 0,
    rules: TradeRules | None = None,
    inventory: Mapping[Item | str, int] | None = None,
) -> Decision
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `give` | mapping | Yes | What you hand over, as `{item: quantity}` |
| `receive` | mapping | Yes | What you get, in the same form |
| `give_medals` | `int` | No | Medals you add. They cost you all of them |
| `receive_medals` | `int` | No | Medals they add. You get 90% of them |
| `rules` | `TradeRules` | No | Your [settings](../settings.md). Default: never at a loss |
| `inventory` | mapping | No | Everything you own. With it, copies above `reserve` and the wishlist may be given |

**Returns** a [`Decision`](../types.md#decision). Its `action` is `accept`, `decline` or
`review`, its `reason` is one of the [reasons](../types.md#reasons).

**Raises** `ValueError` for a wrong quantity, `WttdError` if the website cannot be asked.
An error is not an answer: ask again before doing anything.

## Examples

```python
from wttd import WttdClient

with WttdClient() as wttd:
    decision = wttd.decide_trade(
        give={"Leopard 2A-RC": 1},
        receive={"LAV-AD": 2},
    )
    print(decision.action, decision.reason, decision.trade.profit)
```

```text
accept ok 48
```

Ask for a profit and protect an item:

```python
from wttd import TradeRules, WttdClient

rules = TradeRules(min_profit_percent=10, keep=["TO-55"])

with WttdClient() as wttd:
    for give in ({"Leopard 2A-RC": 1}, {"TO-55": 1}):
        decision = wttd.decide_trade(give, {"LAV-AD": 2}, rules=rules)
        print(decision.action, decision.reason, decision.items)
```

```text
decline low_profit ()
decline protected_item ('TO-55',)
```

A name nobody knows is never counted as 0:

```python
from wttd import WttdClient

with WttdClient() as wttd:
    decision = wttd.decide_trade({"BTR-80": 1}, {"Gold": 1})
    print(decision.action, decision.reason, decision.suggestions)
```

```text
review unknown_item ('Gold Rush', 'Gold Ore', 'Black Gold')
```

## Notes

- `review` means that a person has to look: a price is missing, or, with
  `allow_review`, the trade is doubtful.
- A trade that already pays without an unknown extra item is accepted.
- [How a trade is judged](../how-it-works.md#how-a-trade-is-judged) has every rule.
