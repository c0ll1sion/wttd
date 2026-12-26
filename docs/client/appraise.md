# appraise

Adds up one side of a trade without sending a request.

```py
appraise(offer: Iterable[tuple[Item, int]], medals: int = 0) -> float
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `offer` | pairs | Yes | `(item, quantity)` pairs |
| `medals` | `int` | No | Medals added to this side, counted at 90% |

**Returns** the exact total in medals, not rounded.

**Raises** `UnpricedItemError` for an item without a price, `ValueError` for a quantity
below 1 or negative medals.

## Example

Fetch the items once, then compare as many trades as you like:

```python
from wttd import TradeResult, WttdClient, appraise

with WttdClient() as wttd:
    leopard = wttd.find("Leopard 2A-RC")
    lav = wttd.find("LAV-AD")

for count in (1, 2):
    given, received = appraise([(leopard, 1)]), appraise([(lav, count)], medals=100)
    print(count, TradeResult(given, received).profit)
```

```text
1 -236
2 138
```
