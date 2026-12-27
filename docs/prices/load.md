# PriceBook.load

Fetches prices ahead of time, so that no trade waits for them.

```py
prices.load(names: Iterable[str], max_age: float) -> list[str]
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `names` | names | Yes | Item names. Fresh ones are skipped |
| `max_age` | `float` | Yes | Seconds after which a price is fetched again |

**Returns** the names the website does not know.

**Raises** `WttdError` if the website cannot be asked and nothing is cached.

## Example

Load your inventory and wishlist before the first trade, and catch typos:

```python
from wttd import PriceBook, WttdClient

inventory = {"Leopard 2A-RC": 2, "LAV-AD": 3}
wishlist = {"F-35G Lightning II": 1, "F-35Z": 1}

with WttdClient() as wttd:
    unknown = PriceBook(wttd).load([*inventory, *wishlist], max_age=600)
    print("Check these names:", unknown)
```

```text
Check these names: ['F-35Z']
```

## Notes

- For more than a few names it fetches the [whole list](load_all.md) first, which takes
  about twenty seconds. A price file keeps the prices for the next run.
