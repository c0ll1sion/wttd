# top_items

Gets the five most expensive items.

```py
wttd.top_items(by: Currency = Currency.MEDALS) -> list[Item]
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `by` | `Currency` | No | `Currency.MEDALS` (default) or `Currency.ROBUX` |

**Returns** five [`Item`](../types.md#item) objects, the most expensive first.

**Raises** `ValueError` if `by` is not a known currency.

## Example

```python
from wttd import WttdClient

with WttdClient() as wttd:
    for place, item in enumerate(wttd.top_items(), start=1):
        print(f"{place}. {item.name}: {item.raw_value}")
```

```text
1. Independence X: 17.3k
2. F-117N Seahawk: 16.0k
3. BMD-4M: 15.5k
4. AH-64 Apache Longbow: 13.2k
5. TOS-01 Buratino: 11.2k
```
