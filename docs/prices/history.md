# PriceBook.history

Gets the whole price history of an item and keeps it for an hour.

```py
prices.history(item: Item) -> list[PricePoint]
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `item` | `Item` | Yes | The item |

**Returns** a list of [`PricePoint`](../types.md#pricepoint), the oldest first.

**Raises** `WttdError` if the website cannot be asked.

## Example

```python
from wttd import PriceBook, WttdClient

with WttdClient() as wttd:
    prices = PriceBook(wttd)
    item = prices.find("F-35G Lightning II", max_age=600)
    print(max(point.price for point in prices.history(item)))
```

```text
5200
```

The bot uses it for `max_price_swing_percent`. For a shorter period, use
[`price_history`](../client/price_history.md) of the client.
