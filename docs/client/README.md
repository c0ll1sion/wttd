# WttdClient

Reads prices from [wttd.trade](https://wttd.trade) and judges trades with them. It needs
no account or API key.

```python
from wttd import WttdClient

with WttdClient(user_agent="MyBot/1.0") as wttd:
    print(wttd.find("Gold Rush").raw_value)
```

```text
39
```

## Methods

| Method | What it does |
|---|---|
| [`search`](search.md) | Finds items by a text |
| [`find`](find.md) | Gets one item by its exact name |
| [`top_items`](top_items.md) | Gets the five most expensive items |
| [`worth_at_most`](worth_at_most.md) | Gets items of the same price or cheaper |
| [`worth_at_least`](worth_at_least.md) | Gets items of the same price or dearer |
| [`price_history`](price_history.md) | Gets how a price changed |
| [`recent_updates`](recent_updates.md) | Gets the latest price changes |
| [`watch_updates`](watch_updates.md) | Follows price changes |
| [`evaluate_trade`](evaluate_trade.md) | Counts a trade like the website |
| [`decide_trade`](decide_trade.md) | Accepts or declines under your rules |
| [`suggest_offer`](suggest_offer.md) | Picks what to give |
| [`close`](close.md) | Releases the connections |

[`appraise`](appraise.md) is a function next to the client: it adds up a side from items
you already have. [`to_dict`](to_dict.md) turns any answer into plain data for JSON.

## Options

All are optional and passed by name.

| Option | Default | Description |
|---|---|---|
| `user_agent` | `wttd-client/<version>` | Name your program sends to the website |
| `timeout` | `15` | Seconds to wait for a response |
| `min_interval` | `1` | Least seconds between two requests |
| `max_retries` | `3` | Retries after network errors, `429` and `5xx` |
| `cache` | `True` | Reuse responses for as long as the website allows |
| `session` | `None` | Your own `requests.Session`, for example with a proxy. `max_retries` does not apply to it |

## Threads and asyncio

One client can be shared between threads; its requests are sent one at a time. The calls
block, so in `asyncio` run them in a thread:

```python
import asyncio

from wttd import WttdClient


async def main() -> None:
    with WttdClient() as wttd:
        item = await asyncio.to_thread(wttd.find, "Gold Rush")
        print(item.name)


asyncio.run(main())
```

```text
Gold Rush
```
