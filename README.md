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
- Auto-trading brain: wishlist, offers, refusals, limits, with a JSON interface
- Command line tool with table and JSON output
- Typed library with immutable models

wttd is read-only: it does not log in or touch the game. It can say whether a
trade is worth taking; acting on that is up to you.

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
wttd auto                             # JSON requests on stdin, see Auto-trading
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
| `decide_trade(give, receive, give_medals=0, receive_medals=0, rules=None)` | `Decision` |
| `suggest_offer(inventory, receive, receive_medals=0, rules=None, max_items=18, tried=())` | `Decision` |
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
| `TradeRules`, `BotSettings` | the [settings](#settings) |
| `TradeWindow` | `give`, `receive`, `give_medals`, `receive_medals` |
| `Step` | `command`, `reason`, `trade_id`, `revision`, `player`, `targets`, `give`, `decision` |
| `Wish` | `quantity`, `priority` |
| `Decision` | `action`, `reason`, `items`, `suggestions`, `trade`, `required_percent`, `give_demand`, `receive_demand`, `give`, `skipped` |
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
- A side is worth `sum(price × quantity) + floor(0.9 × added medals)`, with
  added medals capped at 1 000 000 000.
- `profit = received - given`, as a percentage of what you give.
- Both totals and the profit are rounded to whole medals separately, the profit
  after the subtraction. With range prices it can differ by one from the
  difference of the shown totals.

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

## Auto-trading

`TradeBot` runs a whole trade for a trading script: whom to ask, what to put in,
when to press ready. It never touches the game.

| Part | Does |
|---|---|
| Trading script | finds players, reads inventories and the trade window, places and removes items, presses ready |
| Your server | takes the script's requests and calls wttd |
| wttd | prices, offers, verdicts, refusals, limits, log |

> [!WARNING]
> Third-party scripts that automate Roblox break its Terms of Use and can get an
> account banned, together with its inventory.

### Python

```python
from wttd import BotSettings, PriceBook, TradeBot, TradeRules, TradeWindow, Wish
from wttd import WttdClient

rules = TradeRules(wishlist={"F-35G Lightning II": Wish(priority=1)}, keep=["TO-55"])
inventory = {"B-1R Regional": 1, "Leopard 2A-RC": 2, "Ekranoplan": 1, "LAV-AD": 3}

with WttdClient() as wttd:
    prices = PriceBook(wttd, "prices.json")
    prices.load([*inventory, *rules.wishlist], max_age=600)  # before the first trade
    bot = TradeBot(prices, BotSettings(rules=rules, test_mode=True))

    print(bot.choose({"Bob": {"F-35G Lightning II": 1}}, inventory).player)
    step = bot.open("Bob", inventory, "F-35G Lightning II")
    print(step.command, step.give)  # place these
    step = bot.update(TradeWindow(give=step.give))
    print(step.command, step.reason)
```

### The loop the script follows

1. `choose` answers `request`: send that player a trade.
2. `open` answers `place`: make your side exactly `give`, with no medals.
3. `update` with the window on every change **and about twice a second**, and do
   what comes back: `place`, `wait`, `ready`, `ask_user` or `decline`.
4. On `ready`, call `confirm` with the window as it is now. Press ready only if it
   returns `true`, and call it again before any final confirmation.
5. After a completed trade call `finish` with the new inventory. If the player
   left or closed the window call `close`.

Press nothing on any other answer, including none at all. If your server does not
answer, retry a couple of times, then decline.

### From other languages

`wttd auto` reads one JSON request per line on standard input and writes one JSON
answer per line. Run it once and keep it: it holds the trade, the refusals and
the price cache. `--prices FILE` keeps prices between runs, `--log FILE` writes
the trade log there instead of standard error. In Python the same is
`JsonApi(client).handle(request)`.

| `op` | Fields | Answer |
|---|---|---|
| `settings` | `settings` | `ok` |
| `load` | `names`, `max_age`? | `unknown` names |
| `choose` | `players`, `inventory` | step |
| `open` | `player`, `inventory`, `target`? | step |
| `update` | `give`, `receive`, `give_medals`?, `receive_medals`?, `trade`? | step |
| `review` | `trade`, `revision`, `accept` | step |
| `confirm` | `trade`, `revision`, `give`, `receive`, medals? | `confirmed` |
| `finish` | `inventory`, `trade`? | what is still wanted |
| `close` | `trade`? | `ok` |
| `decide` | `give`, `receive`, medals?, `settings`? | decision |
| `suggest` | `inventory`, `receive`, `receive_medals`?, `settings`?, `max_items`?, `tried`? | decision |

```json
{"op": "settings", "settings": {"wishlist": {"F-35G Lightning II": 1}, "allow_loss": false}}
{"op": "open", "player": "Bob", "target": "F-35G Lightning II", "inventory": {"Ekranoplan": 1, "Leopard 2A-RC": 2}}
{"op": "update", "give": {"Ekranoplan": 1, "Leopard 2A-RC": 1}, "receive": {}}
```

A step:

```json
{"command": "place", "reason": "offer", "trade": "9f1c2a7b", "revision": 0,
 "player": "Bob", "targets": ["F-35G Lightning II"],
 "give": {"Ekranoplan": 1, "Leopard 2A-RC": 1}, "verdict": {"action": "offer"}}
```

`verdict` is the decision behind the step, with `given`, `received`,
`profit_percent` and so on. `{"action": "error", "command": "wait"}` answers a
request that could not be handled. Answers about another trade or an older
revision are ignored.

### How a trade goes

- **Target.** Among the wishlist items players have: highest priority, then the
  most valuable, as long as your inventory can pay for it.
- **Offer.** You put your items in first, then wait for theirs.
- **Changes.** Any change on either side cancels the previous verdict. The window
  is judged after `settle_time` of quiet.
- **Refusal.** The player takes a wanted item out after your offer was in place,
  even if it comes back. The next offer is new and gives as much or a little
  more. After `max_refusals` the player is not asked for that item again.
- **Another wishlist item** instead or in addition: a new offer for what is there.
  Items that are not wished for are not counted unless `count_unwanted_items`.
- **Declined** when they put in something else, take too long, or nothing within
  your limits is left to offer.
- **Review** is never accepted by itself: the bot asks, and declines after
  `review_timeout`. Unknown items, items without a price and prices older than
  `max_price_age` are always a review, never a value of 0.

### How an offer is judged

```text
needed profit = min_profit_percent
              + demand lost x demand_penalty_percent
              + extra items received x split_penalty_percent
```

The demand of a side is the average demand of its items weighted by value;
medals count as demand 10. With `allow_loss`, a trade that brings a wishlist item
only has to stay within `max_loss_percent` **and** `max_loss_value`, and the
session's losses within `max_session_loss`. The limit is on the whole trade, so
it does not grow with new offers.

In this order: declined for a blocked item, junk or too many skins; declined for
giving a protected item; `review` for what cannot be priced; declined if it does
not pay; declined (or `review` with `allow_review`) for a gift, an unrated item,
a suspiciously high profit or an unstable price; otherwise accepted.

### Junk and skins

For the other side:

- **Junk** is cheap and unwanted: below `junk_value_below` **and** below
  `junk_demand_below`. A skin below `cheap_skin_below` is junk whatever its
  demand. Legendary and Mythic skins and wishlist items never are.
- **Only skins** is refused.
- A trade of up to `small_trade_items` items may be half skins, if its vehicles
  have at least `min_vehicle_demand`. A larger one may hold at most
  `max_skin_percent` skins.
- Without the skins, the rest must still be worth `vehicle_cover_percent` of what
  you give, so skins cannot pad the price.

A skin you put on the wishlist is exempt from the skin rules.

### How your offer is picked

It never holds wishlist, `keep` or received items, and leaves `reserve` in your
inventory. The first offer asks for at most `start_profit_percent` profit. Among
offers worth that much it picks, in this order: the fewest skins, the lowest
price (within 2% counts as equal), duplicates before last copies, fewer items.
For a vehicle, skins only fill a gap, within the same limits as above, and cheap
ones are never used. Nothing below `min_offer_percent` is offered.

### Settings

`BotSettings`:

| Setting | Default | Description |
|---|---|---|
| `max_refusals` | `3` | Refusals before a player is skipped for an item; also offers per target |
| `slots` | `18` | Items one side of the window takes |
| `settle_time` | `2` | Seconds of quiet before judging |
| `item_timeout` | `30` | Seconds the other side may take |
| `review_timeout` | `30` | Seconds you may take to decide |
| `request_cooldown` | `10` | Seconds between trade requests |
| `max_price_age` | `3600` | Seconds a price stays usable |
| `price_retries` | `2` | Tries to reach the website before declining |
| `max_session_loss` | `1000` | Most medals to lose in one session |
| `test_mode` | `false` | Judge and log, never press ready |

`TradeRules` (`BotSettings.rules`; in JSON all settings are one flat object):

| Setting | Default | Description |
|---|---|---|
| `wishlist` | `{}` | `{name: quantity}` or `{name: {quantity, priority}}`; quantity is how many to own |
| `keep` | `[]` | Never give |
| `reserve` | `{}` | How many of an item to keep |
| `avoid` | `[]` | Never receive |
| `min_profit_percent` | `0` | Profit needed; `0` allows an even swap |
| `allow_loss` | `false` | Allow a loss for a wishlist item |
| `max_loss_percent` | `5` | Loss limit in percent |
| `max_loss_value` | `500` | Loss limit in medals |
| `start_profit_percent` | `15` | Profit the first offer aims for |
| `raise_percent` | `3` | Step up after a refusal |
| `min_offer_percent` | `70` | Smallest offer, as a share of the most you would pay |
| `use_demand` | `true` | Look at demand |
| `demand_penalty_percent` | `5` | Extra profit per point of demand lost |
| `demand_gain_discount_percent` | `0` | The most the needed profit drops when demand rises |
| `split_penalty_percent` | `5` | Extra profit per extra item received |
| `reject_junk` | `true` | Refuse junk |
| `junk_value_below` | `50` | Junk is worth less than this |
| `junk_demand_below` | `2` | Junk has less demand than this |
| `limit_skins` | `true` | Apply the skin rules |
| `cheap_skin_below` | `50` | Cheaper skins are junk |
| `small_trade_items` | `4` | Largest trade that may be half skins |
| `max_skin_percent` | `25` | Most skins in a larger trade |
| `vehicle_cover_percent` | `90` | Share of your side the rest must cover |
| `min_vehicle_demand` | `3` | Least vehicle demand in a small trade with skins |
| `count_unwanted_items` | `false` | Count items not on the wishlist |
| `accept_unrated` | `false` | Accept received items with a demand of 0 |
| `accept_gifts` | `false` | Accept offers where you give nothing |
| `max_profit_percent` | off | Doubt offers better than this |
| `max_price_swing_percent` | off | Doubt prices this far from the last 30 days |
| `allow_review` | `false` | Turn those doubts into `review` |

An unknown or misspelled setting is an error, never silently ignored.

### Good to know

- Item names must be spelled as on wttd.trade; nothing similar is substituted.
- A price that is not cached takes one to two seconds, so `load` your inventory
  and wishlist at start, and again every few minutes in the background.
- The slot count of 18 comes from a third-party calculator. Set `slots` to what
  your game shows.
- Refusals, the session's loss and received items are forgotten when the
  process ends.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and [CHANGELOG.md](CHANGELOG.md).

## License

[MIT](LICENSE)
