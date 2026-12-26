# suggest_offer

Picks what to give from your inventory for what you want.

```py
wttd.suggest_offer(
    inventory: Mapping[Item | str, int],
    receive: Mapping[Item | str, int],
    *,
    receive_medals: int = 0,
    rules: TradeRules | None = None,
    tried: Sequence[Mapping[Item | str, int]] = (),
    medals: int = 0,
) -> Decision
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `inventory` | mapping | Yes | Everything you own, as `{item: quantity}` |
| `receive` | mapping | Yes | What you want, in the same form |
| `receive_medals` | `int` | No | Medals they add |
| `rules` | `TradeRules` | No | Your [settings](../settings.md) |
| `tried` | sequence of mappings | No | Offers already shown. The next one is different |
| `medals` | `int` | No | Medals you have, used according to `medal_percent` |

**Returns** a [`Decision`](../types.md#decision) with the action `offer` and the items in
`give` and `give_medals`. If nothing fits, the action is `decline`.

**Raises** `ValueError` for a wrong quantity, `WttdError` if the website cannot be asked.

## Examples

```python
from wttd import WttdClient

inventory = {"B-1R Regional": 1, "Ekranoplan": 1, "Leopard 2A-RC": 2, "LAV-AD": 3}

with WttdClient() as wttd:
    plan = wttd.suggest_offer(inventory, {"F-35G Lightning II": 1})
    print(plan.action, plan.give)
    print(plan.trade.given, "for", plan.trade.received)
```

```text
offer {'B-1R Regional': 1, 'Leopard 2A-RC': 1, 'LAV-AD': 1}
4474 for 5100
```

Show three different offers:

```python
from wttd import Action, WttdClient

inventory = {"B-1R Regional": 1, "Ekranoplan": 1, "Leopard 2A-RC": 2, "LAV-AD": 3}
tried = []

with WttdClient() as wttd:
    for _ in range(3):
        plan = wttd.suggest_offer(inventory, {"F-35G Lightning II": 1}, tried=tried)
        if plan.action is not Action.OFFER:
            break
        tried.append(plan.give)
        print(plan.trade.given, plan.give)
```

```text
4474 {'B-1R Regional': 1, 'Leopard 2A-RC': 1, 'LAV-AD': 1}
4600 {'Ekranoplan': 1, 'Leopard 2A-RC': 1}
4522 {'B-1R Regional': 1, 'LAV-AD': 3}
```

Pay half of the price in medals and keep the Ekranoplan:

```python
from wttd import TradeRules, WttdClient

inventory = {"B-1R Regional": 1, "Ekranoplan": 1, "Leopard 2A-RC": 2, "LAV-AD": 3}
rules = TradeRules(medal_percent=50, keep=["Ekranoplan"])

with WttdClient() as wttd:
    plan = wttd.suggest_offer(
        inventory, {"F-35G Lightning II": 1}, rules=rules, medals=5000
    )
    print(plan.give, plan.give_medals)
```

```text
{'Leopard 2A-RC': 2, 'LAV-AD': 3} 2464
```

## Notes

- The first offer asks for at most `start_profit_percent` profit, 15 by default.
- Items in `keep`, wished quantities and the `reserve` are never offered.
- `skipped` lists inventory names that have no price or are unknown.
- [How an offer is built](../how-it-works.md#how-an-offer-is-built) has the order in which
  offers are preferred.
