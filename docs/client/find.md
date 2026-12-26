# find

Gets the one item with exactly this name.

```py
wttd.find(name: str) -> Item
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `name` | `str` | Yes | Full name of the item. Case does not matter |

**Returns** an [`Item`](../types.md#item).

**Raises**

| Error | When |
|---|---|
| `ItemNotFoundError` | No item has this name. `suggestions` lists similar names |
| `AmbiguousItemError` | Several items share the name. `suggestions` lists their ids |
| `ValueError` | `name` is blank |

## Examples

Look at the price and the demand:

```python
from wttd import WttdClient

with WttdClient() as wttd:
    item = wttd.find("F-35G Lightning II")
    print(item.name, item.value, item.demand, item.rarity)
```

```text
F-35G Lightning II 5100.0 5.4 Legendary
```

Help the user with a typo or half a name:

```python
from wttd import ItemNotFoundError, WttdClient

with WttdClient() as wttd:
    try:
        wttd.find("F-35G")
    except ItemNotFoundError as error:
        print("Did you mean:", ", ".join(error.suggestions))
```

```text
Did you mean: F-35G Lightning II
```

## Notes

- A similar name is never taken instead, so a bot cannot trade the wrong item.
- `value` is `None` for an item without a price, for example an untradable one.
- Every call may send a request. A bot should look prices up through
  [`PriceBook.find`](../prices/find.md), which keeps them.
