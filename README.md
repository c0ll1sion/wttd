# wttd

Unofficial Python client and command line tool for
[WTTD](https://wttd.trade), the War Tycoon Trading Database: item values, price
history and trade evaluation.

[![CI](https://github.com/c0ll1sion/wttd/actions/workflows/ci.yml/badge.svg)](https://github.com/c0ll1sion/wttd/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

> [!NOTE]
> Official WTTD website: **<https://wttd.trade>**.
> This project is independent and not affiliated with WTTD or Roblox.

## Features

- Item search and exact lookup by name
- Community prices in medals and Robux, demand and rarity
- Price history and a live feed of price changes
- Trade calculator with the same rules as the website
- Command line tool with table and JSON output
- Typed library with immutable models

The client is read-only: it does not log in, trade or automate anything in the
game.

## Installation

Requires Python 3.11+ and Git. No account or API key is needed.

```bash
pip install git+https://github.com/c0ll1sion/wttd.git
```

To install only the command line tool with [uv](https://docs.astral.sh/uv/):

```bash
uv tool install git+https://github.com/c0ll1sion/wttd.git
```

To run from source:

```bash
git clone https://github.com/c0ll1sion/wttd.git
cd wttd
uv run wttd top
```

## Command line

```bash
wttd top                              # five most expensive items
wttd top --by robux
wttd search gold                      # search names and descriptions
wttd item "Gold Rush"                 # one item by its exact name
wttd history "Gold Rush" --range year # today, 5days, 30days, year, alltime
wttd worth "Gold Rush" --at-least     # same price or higher (--at-most: lower)
wttd updates -n 10                    # recently repriced items, 1 to 20
wttd watch --interval 60              # follow price changes until Ctrl+C
wttd trade --give "Gold Rush:2" --receive BTR-80 --receive-medals 30
wttd quote                            # quote from the home page
```

Every command accepts `--json`, `--timeout SECONDS` and `--user-agent TEXT`.
For several items in a trade, repeat `--give` or `--receive`.

Exit codes: `0` success, `1` request or lookup error, `2` wrong usage,
`130` interrupted.

> [!TIP]
> `watch` prints nothing until a price changes. To see the latest changes right
> away, run `wttd updates`.

## Library

```python
from wttd import WttdClient

with WttdClient() as wttd:
    result = wttd.evaluate_trade(
        give={"Gold Rush": 2},
        receive={"BTR-80": 1},
        receive_medals=30,
    )
    print(result.given, result.received, result.profit, result.verdict)
```

### Client options

| Parameter | Default | Description |
|---|---|---|
| `user_agent` | `wttd-client/<version>` | Name your program sends to the website |
| `timeout` | `15.0` | Seconds to wait for a response |
| `min_interval` | `1.0` | Minimum seconds between requests |
| `max_retries` | `3` | Retries for network errors, `429` and `5xx` |
| `cache` | `True` | Cache responses as the website's `Cache-Control` allows |
| `session` | `None` | Your own `requests.Session`, for example with a proxy |

A client can be shared between threads; requests are sent one at a time.
`max_retries` does not apply to your own session.

### Methods

| Method | Returns |
|---|---|
| `search(query)` | Up to 10 matching items |
| `find(name)` | The item with exactly this name, ignoring case |
| `top_items(by=Currency.MEDALS)` | Top 5 by medals or Robux |
| `worth_at_most(item)` | Up to 20 items priced the same or lower |
| `worth_at_least(item)` | Up to 20 items priced the same or higher |
| `price_history(item, time_range=TimeRange.MONTH)` | Price points, oldest first |
| `recent_updates(limit=8)` | Recently repriced items |
| `watch_updates(interval=120, ...)` | Endless iterator of new price updates |
| `evaluate_trade(give, receive, give_medals=0, receive_medals=0)` | `TradeResult` |
| `quote()` | Quote from the home page |

An `item` argument is an `Item` or its exact name. If the name is not found,
`ItemNotFoundError` lists similar ones.

### Models

| Model | Fields and properties |
|---|---|
| `Item` | `id`, `name`, `description`, `type`, `rarity`, `value`, `raw_value`, `robux_price`, `demand`, `year`, `limited`, `animated`, `bullet_vfx` |
| `PricePoint` | `at`, `price` |
| `PriceUpdate` | `item_id`, `name`, `history`, `current`, `previous`, `change_percent` |
| `TradeResult` | `given`, `received`, `profit`, `profit_percent`, `verdict` |
| `Quote` | `text`, `author`, `avatar_url` |

`value` is in medals and is `None` for items without a price. `raw_value` is the
price as shown on the website, such as `17.3k`.

### Errors

```text
WttdError
├── TransportError          network failure or timeout
├── ApiError                HTTP error: .status, .message
│   ├── AccessDeniedError   403
│   └── RateLimitError      429: .retry_after
├── ResponseFormatError     unexpected response format
├── ItemNotFoundError       .name, .suggestions
└── UnpricedItemError       .item
```

Invalid arguments raise `ValueError`.

### Watching price changes

```python
from wttd import WttdClient

with WttdClient() as wttd:
    for update in wttd.watch_updates(interval=60, on_error=print):
        print(update.name, update.previous.price, "->", update.current.price)
```

> [!WARNING]
> Keep the interval at 60 seconds or more. Each poll downloads about 1 MB before
> compression, and polling faster does not make prices change sooner.

The client is blocking. In an `asyncio` application call it from a worker thread,
for example `await asyncio.to_thread(wttd.find, "Gold Rush")`.

## Trade calculator

The rules match the calculator on the website:

- `17.3k` is 17300, `1.5m` is 1500000, a range such as `10-20` counts as 15.
- A side is worth `sum(price × quantity) + floor(0.9 × added medals)`.
- `profit = received - given`, as a percentage of what you give.

| First matching condition | Verdict |
|---|---|
| either side is 0 | Waiting... |
| profit ≥ 1500% | stop the cap. |
| profit ≥ 300% | WHAT! |
| profit ≥ 85% | Nice! |
| profit > 0 | Profit |
| loss ≤ 5% | Fair Trade |
| loss ≥ 150% of what you receive | are you serious. |
| loss ≥ 85% of what you receive | yeah.. no lmao. |
| otherwise | Loss |

Items without a price raise `UnpricedItemError`; the website counts them as 0.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and [CHANGELOG.md](CHANGELOG.md).

## License

[MIT](LICENSE)
