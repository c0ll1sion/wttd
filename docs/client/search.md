# search

Finds items whose name or description contains a text.

```py
wttd.search(query: str) -> list[Item]
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `query` | `str` | Yes | Text to look for. Case does not matter |

**Returns** up to 10 [`Item`](../types.md#item) objects, an exact name match first,
or an empty list.

**Raises** `ValueError` if `query` is blank, and any [request error](../types.md#errors).

## Examples

Show everything with "gold" in its name:

```python
from wttd import WttdClient

with WttdClient() as wttd:
    for item in wttd.search("gold"):
        print(f"{item.name}: {item.raw_value}")
```

```text
Gold Rush: 39
Gold Ore: 34
Black Gold: 3
```

Keep only items people ask for:

```python
from wttd import WttdClient

with WttdClient() as wttd:
    wanted = [item.name for item in wttd.search("gold") if item.demand >= 5]
    print(wanted)
```

```text
['Gold Rush']
```

## Notes

- The website never returns more than 10 items. Use a longer text to narrow it down.
- For one item whose name you know, use [`find`](find.md): it never guesses.
