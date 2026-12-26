# PriceBook.find

Gets an item by its exact name or id, from the cache if it is fresh enough.

```py
prices.find(reference: str | Item, max_age: float) -> Item
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `reference` | `str` or `Item` | Yes | Exact name or id. An `Item` is returned as it is |
| `max_age` | `float` | Yes | Seconds after which the price is fetched again |

**Returns** an [`Item`](../types.md#item). If the website cannot be asked, an old price is
returned rather than nothing: check it with [`is_stale`](is_stale.md).

**Raises** `ItemNotFoundError`, `AmbiguousItemError`, and `WttdError` if the website cannot
be asked and nothing is cached.

## Example

An id works where several items share a name:

```python
from wttd import PriceBook, WttdClient

with WttdClient() as wttd:
    prices = PriceBook(wttd)
    prices.find("Gold Rush", max_age=600)
    print(prices.find("skins-305", max_age=600).name)
```

```text
Gold Rush
```
