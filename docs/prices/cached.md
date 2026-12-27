# PriceBook.cached

Gets an item without asking the website.

```py
prices.cached(name: str) -> Item | None
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `name` | `str` | Yes | Name or id |

**Returns** the [`Item`](../types.md#item) with its last known price, however old, or `None`
if it was never fetched or several items have this name.

## Example

```python
from wttd import PriceBook, WttdClient

with WttdClient() as wttd:
    prices = PriceBook(wttd)
    print(prices.cached("BTR-80"))
    prices.load(["BTR-80"], max_age=600)
    print(prices.cached("BTR-80").value)
```

```text
None
50.0
```
