# PriceBook.is_stale

Tells whether the cached price of an item is too old.

```py
prices.is_stale(item: Item, max_age: float) -> bool
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `item` | `Item` | Yes | An item returned by [`find`](find.md) |
| `max_age` | `float` | Yes | Oldest acceptable age in seconds |

**Returns** `True` if the price is older. An item this book never held is not stale.

## Example

```python
from wttd import PriceBook, WttdClient

with WttdClient() as wttd:
    prices = PriceBook(wttd)
    item = prices.find("BTR-80", max_age=600)
    if prices.is_stale(item, max_age=600):
        print("The website did not answer, this price is old")
    else:
        print(item.value)
```

```text
50.0
```
