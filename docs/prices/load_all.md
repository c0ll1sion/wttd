# PriceBook.load_all

Fetches the price list of the website, twenty items per request.

```py
prices.load_all(max_age: float, seconds: float | None = None) -> bool
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `max_age` | `float` | Yes | Seconds after which the list is fetched again |
| `seconds` | `float` | No | Return after about this long, finished or not |

**Returns** `True` if the list is complete, `False` if you should call it again.

**Raises** `WttdError` if the website cannot be asked.

## Example

Load in parts, so that your script does not freeze:

```python
from wttd import PriceBook, WttdClient

with WttdClient() as wttd:
    prices = PriceBook(wttd)
    while not prices.load_all(max_age=3600, seconds=2):
        print("still loading")
    print(prices.cached("Gold Rush").value)
```

```text
39.0
```

## Notes

- The whole list takes about twenty seconds. The bot loads it by itself when it needs it.
- Items worth a couple of medals may be left out, because many of them share one price.
  [`find`](find.md) fetches them one by one.
