# worth_at_least

Gets items worth the same as an item, or more.

```py
wttd.worth_at_least(item: Item | str) -> list[Item]
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `item` | `Item` or `str` | Yes | The item to compare with, or its exact name |

**Returns** up to 20 [`Item`](../types.md#item) objects, the cheapest first, without the
item itself.

**Raises** `ItemNotFoundError` for an unknown name, `UnpricedItemError` if the item has
no price.

## Example

Find the next upgrade that people actually want:

```python
from wttd import WttdClient

with WttdClient() as wttd:
    for item in wttd.worth_at_least("Gold Rush"):
        if 4 <= item.demand and item.value < 100:
            print(f"{item.name}: {item.raw_value}, demand {item.demand:g}")
```

```text
BTR-80: 50, demand 4.8
Doppler: 58, demand 5.5
Ice Lake: 72, demand 4.1
```
