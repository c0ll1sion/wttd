# Types

[Models](#models) · [Commands](#commands) · [Actions](#actions) · [Reasons](#reasons) ·
[Errors](#errors)

All of them are imported from `wttd`. Models cannot be changed after they are created.

## Models

### Item

| Field | Type | Description |
|---|---|---|
| `id` | `str` | Id on the website, such as `skins-305` |
| `name` | `str` | Name |
| `description` | `str` | Description from the website |
| `type` | `str` | `vehicles`, `weapons` or `skins` |
| `rarity` | `str` | `Common`, `Mythic`, `Limited` and so on |
| `value` | `float` or `None` | Price in medals, `None` without a price |
| `raw_value` | `str` | Price as the website shows it: `45`, `17.3k`, `Untradable` |
| `robux_price` | `int` or `None` | Price in Robux |
| `demand` | `float` | Demand from 0 to 10, where 0 also means not rated |
| `year` | `str` or `None` | Release year |
| `limited` | `bool` | Whether it is limited |
| `animated` | `bool` | Whether it is animated |
| `bullet_vfx` | `bool` | Whether it has bullet effects |

### PricePoint

| Field | Type | Description |
|---|---|---|
| `at` | `datetime` | When the price was set, in UTC |
| `price` | `float` | Price in medals |

### PriceUpdate

| Field | Type | Description |
|---|---|---|
| `item_id` | `str` | Id of the item |
| `name` | `str` | Name of the item |
| `history` | tuple of `PricePoint` | Recent points, the oldest first |
| `previous`, `current` | `PricePoint` | The last two points |
| `change_percent` | `float` or `None` | Change between them |

### TradeResult

| Field | Type | Description |
|---|---|---|
| `given` | `int` | Worth of what you hand over |
| `received` | `int` | Worth of what you get |
| `profit` | `int` | Difference; negative is a loss |
| `profit_percent` | `float` or `None` | Profit in percent of `given`, `None` if you give nothing |
| `verdict` | `Verdict` | [Label](client/evaluate_trade.md#how-a-side-is-counted) of the website |

### Decision

| Field | Type | Description |
|---|---|---|
| `action` | `Action` | [What to do](#actions) |
| `reason` | `Reason` | [Why](#reasons) |
| `items` | tuple of `str` | Items the reason is about |
| `suggestions` | tuple of `str` | Similar names for an unknown item |
| `trade` | `TradeResult` or `None` | The numbers, `None` if it did not come to that |
| `required_percent` | `float` or `None` | Profit the rules asked for |
| `give_demand`, `receive_demand` | `float` or `None` | Average demand of each side by value, without unrated items |
| `give` | mapping | Items to put in, for `offer` |
| `give_medals` | `int` | Medals to put in, for `offer` |
| `skipped` | tuple of `str` | Inventory names that could not be used |

### Step

| Field | Type | Description |
|---|---|---|
| `command` | `Command` | [What to do](#commands) |
| `reason` | `Reason` | [Why](#reasons) |
| `trade_id` | `str` or `None` | The trade it belongs to |
| `revision` | `int` | Version of the window |
| `player` | `str` or `None` | The other player |
| `targets` | tuple of `str` | Items the trade is about |
| `give`, `give_medals` | mapping, `int` | What to place, for `place` |
| `decision` | `Decision` or `None` | The judgement behind the step, `None` until a changed window is judged again |
| `options` | tuple of `Decision` | What you could give, for `advise` and [`offers`](bot/offers.md) |
| `view` | `TradeView` or `None` | What the window holds and is worth right now, while a trade is open |

### TradeView

| Field | Type | Description |
|---|---|---|
| `give`, `receive` | tuple of `ViewItem` | The items of each side |
| `give_medals`, `receive_medals` | `int` | Medals on each side |
| `trade` | `TradeResult` or `None` | Totals and profit at full prices, `None` while a price is not known |

A decision counts junk as nothing, so its profit may be lower than the one here.

### ViewItem

| Field | Type | Description |
|---|---|---|
| `name` | `str` | Name |
| `quantity` | `int` | Copies in the window |
| `value` | `float` or `None` | Price of one copy |
| `demand` | `float` or `None` | Demand from 0 to 10 |
| `total` | `float` or `None` | Price of all copies |

### TradeWindow

| Field | Type | Description |
|---|---|---|
| `give` | mapping | Your side, as `{name: quantity}` |
| `receive` | mapping | Their side |
| `give_medals`, `receive_medals` | `int` | Medals on each side |

### Wish

| Field | Type | Description |
|---|---|---|
| `quantity` | `int` | How many you want to own. Default 1 |
| `priority` | `int` | Higher is pursued first. Default 0 |

## Commands

| Command | Meaning |
|---|---|
| `request` | Send a trade request to `player` |
| `place` | Make your side exactly `give` and `give_medals` |
| `wait` | Do nothing and report again shortly |
| `ready` | Call `confirm`, then press ready |
| `ask_user` | Ask the user, then call `review` |
| `advise` | Show `options`; the user makes every move |
| `decline` | Decline the trade |
| `idle` | There is no trade |

## Actions

| Action | Meaning |
|---|---|
| `accept` | The trade meets every rule |
| `decline` | It breaks a rule, or there is nothing to offer |
| `review` | A person has to decide |
| `offer` | Put `give` in |

## Reasons

Of a verdict:

| Reason | Meaning |
|---|---|
| `ok` | Accepted |
| `low_profit` | Below `min_profit_percent` |
| `demand_drop` | Not enough profit for the demand you lose |
| `split` | Not enough profit for that many items |
| `loss_limit` | More loss than the trade or the session allows |
| `empty_offer` | You would get nothing |
| `protected_item` | You would give something you keep |
| `blocked_item` | An item from `avoid` |
| `unwanted_rarity` | A rarity you do not accept |
| `unwanted_type` | A section you do not accept |
| `junk_item` | Junk |
| `skins_only` | Nothing but random skins |
| `too_many_skins` | Too many random skins |
| `weak_vehicle` | Random skins next to a vehicle nobody wants |
| `skin_padding` | It does not pay without the random skins |
| `unknown_item` | The website does not know the name |
| `unpriced_item` | The item has no price |
| `stale_price` | The price is too old and could not be refreshed |
| `gift` | They offer far more than you can pay |
| `unrated_demand` | The demand of an item is not rated |
| `profit_too_high` | Above `max_profit_percent` |
| `price_unstable` | The price is far from its usual one |
| `no_offer` | Nothing in the inventory makes a suitable offer |
| `not_enough` | You cannot pay for every copy |

Of a step:

| Reason | Meaning |
|---|---|
| `target` | A player has something you want |
| `offer` | Put these items in |
| `settling` | The window has just changed |
| `waiting_for_item` | The item is not in yet |
| `awaiting_partner` | You are ready, they are not |
| `user_offer` | You changed your side by hand, and as it stands the trade is no good |
| `loading_prices` | Prices are being fetched; report again to go on |
| `no_more_offers` | There is no other offer; the last one stays |
| `awaiting_user` | The user has not answered yet |
| `test_mode` | It would be accepted, but test mode is on |
| `nothing_wanted` | Nobody has something you want and can pay for |
| `cooldown` | Too soon after the last request |
| `busy` | A trade is already open |
| `no_trade` | No trade is open |
| `outdated` | The answer is about an earlier window |
| `timeout` | They took too long |
| `wrong_item` | The item asked for is not wanted |
| `placement_failed` | Your side never showed the offer |
| `prices_unavailable` | The website does not answer |
| `user_declined` | The user said no |
| `review_timeout` | The user did not answer in time |
| `too_many_changes` | The trade kept changing |

## Errors

```text
WttdError
├── TransportError          network failure or timeout
├── ApiError                HTTP error: .status, .message
│   ├── AccessDeniedError   403
│   └── RateLimitError      429: .retry_after
├── ResponseFormatError     the website answered something unexpected
├── ItemNotFoundError       .name, .suggestions
│   └── AmbiguousItemError  .suggestions holds ids
└── UnpricedItemError       .item
```

Catch `WttdError` for all of them. Wrong arguments raise `ValueError`.
