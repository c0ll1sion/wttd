# recent_updates

Gets the items whose price changed most recently.

```py
wttd.recent_updates(limit: int = 8) -> list[PriceUpdate]
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `limit` | `int` | No | How many items, from 1 to 20. Default 8 |

**Returns** a list of [`PriceUpdate`](../types.md#priceupdate), the newest first.

**Raises** `ValueError` if `limit` is out of range.

## Example

```python
from wttd import WttdClient

with WttdClient() as wttd:
    for update in wttd.recent_updates(limit=2):
        before, after = update.previous.price, update.current.price
        print(f"{update.name}: {before:g} -> {after:g} ({update.change_percent:+.1f}%)")
```

```text
BTR-80: 50 -> 49 (-2.0%)
Bob Semple: 196 -> 197 (+0.5%)
```

## Notes

- One response is about 1 MB before compression whatever the `limit`.
- To be told about changes as they happen, use [`watch_updates`](watch_updates.md).
