# evaluate_trade

Tells what a trade is worth, the same way the calculator on the website does.

```py
wttd.evaluate_trade(
    give: Mapping[Item | str, int],
    receive: Mapping[Item | str, int],
    *,
    give_medals: int = 0,
    receive_medals: int = 0,
) -> TradeResult
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `give` | mapping | Yes | What you hand over, as `{item: quantity}` |
| `receive` | mapping | Yes | What you get, in the same form |
| `give_medals` | `int` | No | Medals you add |
| `receive_medals` | `int` | No | Medals they add |

**Returns** a [`TradeResult`](../types.md#traderesult) with both totals, the profit and
the verdict.

**Raises** `ItemNotFoundError`, `UnpricedItemError` for an item without a price, and
`ValueError` if a quantity is below 1 or medals are negative.

## Examples

```python
from wttd import WttdClient

with WttdClient() as wttd:
    result = wttd.evaluate_trade(
        give={"B-1R Regional": 1, "Leopard 2A-RC": 1, "LAV-AD": 1},
        receive={"F-35G Lightning II": 1},
    )
    print(result.given, result.received, result.profit)
    print(f"{result.profit_percent:.1f}%", result.verdict)
```

```text
4474 5100 626
14.0% Profit
```

With medals on their side, of which 10% is lost to the fee:

```python
from wttd import WttdClient

with WttdClient() as wttd:
    result = wttd.evaluate_trade({"Ice Lake": 1}, {"BTR-80": 1}, receive_medals=30)
    print(result.received, result.verdict)
```

```text
77 Profit
```

## How a side is counted

- `17.3k` is 17300, `1.5m` is 1500000, a range such as `10-20` is 15.
- A side is worth `sum(price x quantity) + floor(0.9 x medals)`.
- Totals and the profit are rounded separately, so with range prices the profit can
  differ by one from the difference of the totals.

| First match | Verdict |
|---|---|
| A side is worth 0 | `Waiting...` |
| Profit of 1500% or more | `stop the cap.` |
| Profit of 300% or more | `WHAT!` |
| Profit of 85% or more | `Nice!` |
| Any other profit | `Profit` |
| Even, or a loss up to 5% | `Fair Trade` |
| Loss of 150% or more of what you receive | `are you serious.` |
| Loss of 85% or more of what you receive | `yeah.. no lmao.` |
| Any other loss | `Loss` |

## Notes

- This only counts. To apply your own rules, use [`decide_trade`](decide_trade.md).
- With `Item` objects at hand, [`appraise`](appraise.md) needs no request at all.
