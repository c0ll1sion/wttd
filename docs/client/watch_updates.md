# watch_updates

Follows price changes as they happen.

```py
wttd.watch_updates(
    *,
    interval: float = 120.0,
    limit: int = 20,
    include_existing: bool = False,
    on_error: Callable[[WttdError], None] | None = None,
) -> Iterator[PriceUpdate]
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `interval` | `float` | No | Seconds between polls. Default 120, keep it at 60 or more |
| `limit` | `int` | No | Items compared on each poll, from 1 to 20. Default 20 |
| `include_existing` | `bool` | No | Also yield what is listed at the first poll |
| `on_error` | callable | No | Called with every error, then polling goes on. Without it the error is raised |

**Returns** an endless iterator of [`PriceUpdate`](../types.md#priceupdate), the oldest
first within one poll.

**Raises** `ValueError` for a wrong `interval` or `limit`, at once and not on the first
iteration.

## Examples

Wait for the next change of any price:

```python
from wttd import WttdClient

with WttdClient() as wttd:
    for update in wttd.watch_updates(interval=60):
        print(f"{update.name}: {update.previous.price:g} -> {update.current.price:g}")
        break
```

```text
Ice Lake: 72 -> 74
```

Keep going when the website is down for a moment:

```python
from wttd import AccessDeniedError, WttdClient, WttdError


def report(error: WttdError) -> None:
    if isinstance(error, AccessDeniedError):
        raise error
    print(f"Poll failed: {error}")


with WttdClient() as wttd:
    for update in wttd.watch_updates(interval=60, on_error=report):
        if update.name == "Ice Lake":
            print("Ice Lake is now", update.current.price)
            break
```

```text
Ice Lake is now 74
```

## Notes

- The first poll only records the current prices, so nothing is yielded until a price
  changes. Pass `include_existing=True` to start with the current list.
- The iterator blocks between polls. Run it in its own thread next to other work.
- If more than `limit` prices change between two polls, the oldest changes are missed.
