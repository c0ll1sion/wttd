# close

Releases the network connections.

```py
wttd.close() -> None
```

No parameters. A `with` statement calls it for you, so you rarely need it.

## Example

```python
from wttd import WttdClient

wttd = WttdClient(user_agent="MyBot/1.0")
try:
    print(wttd.find("BTR-80").raw_value)
finally:
    wttd.close()
```

```text
50
```

A [`requests.Session`](README.md#options) you passed in stays open.
