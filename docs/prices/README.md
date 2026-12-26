# PriceBook

Keeps prices, so that a bot answers at once and does not ask the website for the same
item again and again. [`TradeBot`](../bot/README.md) needs one.

```py
PriceBook(client: WttdClient, path: str | PathLike | None = None)
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `client` | `WttdClient` | Yes | Client used to fetch prices |
| `path` | path | No | JSON file that keeps prices between runs |

```python
from wttd import PriceBook, WttdClient

with WttdClient() as wttd:
    prices = PriceBook(wttd, "prices.json")
    prices.load(["Gold Rush", "BTR-80"], max_age=3600)
    print(prices.find("Gold Rush", max_age=3600).value)
```

```text
39.0
```

| Method | What it does |
|---|---|
| [`find`](find.md) | Gets an item, from the cache if it is fresh enough |
| [`load`](load.md) | Fetches many prices ahead of time |
| [`is_stale`](is_stale.md) | Tells whether a price is too old |
| [`history`](history.md) | Gets the whole price history of an item |

A price book can be shared between threads.
