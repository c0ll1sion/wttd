# price_history

Gets how the price of one item changed.

```py
wttd.price_history(item: Item | str, time_range: TimeRange = TimeRange.MONTH) -> list[PricePoint]
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `item` | `Item` or `str` | Yes | The item, or its exact name. An `Item` saves one request |
| `time_range` | `TimeRange` | No | `TODAY`, `FIVE_DAYS`, `MONTH` (default), `YEAR` or `ALL` |

**Returns** a list of [`PricePoint`](../types.md#pricepoint), the oldest first. It may be
empty for a short period.

**Raises** `ItemNotFoundError` for an unknown name, `ValueError` for an unknown period.

## Examples

```python
from wttd import WttdClient

with WttdClient() as wttd:
    for point in wttd.price_history("F-35G Lightning II"):
        print(f"{point.at:%d.%m.%Y}  {point.price:g}")
```

```text
19.12.2026  5100
21.12.2026  5200
23.12.2026  5100
```

See whether the price is near its high:

```python
from wttd import TimeRange, WttdClient

with WttdClient() as wttd:
    item = wttd.find("F-35G Lightning II")
    prices = [point.price for point in wttd.price_history(item, TimeRange.YEAR)]
    print(f"now {item.value:g}, low {min(prices)}, high {max(prices)}")
```

```text
now 5100, low 5100, high 5200
```

## Notes

- A point is a price change, not a day: the price holds until the next point.
- Times are in UTC.
