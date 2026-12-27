# PriceBook.missing

Lists the names that [`find`](find.md) would ask the website about.

```py
prices.missing(names: Iterable[str], max_age: float) -> list[str]
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `names` | names | Yes | Item names or ids |
| `max_age` | `float` | Yes | Oldest acceptable age in seconds |

**Returns** those of the names that have no fresh price.

## Example

```python
from wttd import PriceBook, WttdClient

with WttdClient() as wttd:
    prices = PriceBook(wttd)
    prices.load(["BTR-80"], max_age=600)
    print(prices.missing(["BTR-80", "LAV-AD"], max_age=600))
```

```text
['LAV-AD']
```
