# worth_at_most

Gets items worth the same as an item, or less.

```py
wttd.worth_at_most(item: Item | str) -> list[Item]
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `item` | `Item` or `str` | Yes | The item to compare with, or its exact name |

**Returns** up to 20 [`Item`](../types.md#item) objects, the most valuable first,
without the item itself.

**Raises** `ItemNotFoundError` for an unknown name, `UnpricedItemError` if the item has
no price.

## Example

What you could ask for a Doppler without the other side overpaying:

```python
from wttd import WttdClient

with WttdClient() as wttd:
    for item in wttd.worth_at_most("Doppler")[:3]:
        print(item.name, item.raw_value)
```

```text
BTR-80 50
Phantom Drift 41
Gold Rush 39
```

## Notes

- Many cheap items share one price, so for them the whole list may have that price.
- The opposite is [`worth_at_least`](worth_at_least.md).
