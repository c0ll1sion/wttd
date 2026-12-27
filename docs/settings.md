# Settings

Say what you want, and trade:

```python
from wttd import BotSettings

settings = BotSettings.create(wishlist={"F-35G Lightning II": 1})
```

Everything else already has a value that suits most traders: no trade at a loss, no
random skins or junk as payment, no good item for a pile of cheap ones nobody wants.

## Profiles

A profile changes several settings at once. Whatever you add yourself wins.

```python
from wttd import BotSettings

settings = BotSettings.create(
    "careful",
    wishlist={"F-35G Lightning II": 1},
    keep=["TO-55"],
    min_profit_percent=8,
)
print(settings.rules.min_profit_percent, settings.rules.allow_review)
```

```text
8 True
```

| Profile | For whom | What it changes |
|---|---|---|
| `balanced` | Everybody. The default | Nothing |
| `careful` | You would rather miss a trade than regret one | 5% profit. Asks you when a price is 40% off its usual one |
| `collector` | You want the wishlist, soon | Starts with a better offer, raises it by 5% after a refusal, may lose up to 5% or 500 medals on a wished item |
| `flipper` | You want profit, any item will do | Trades without a wishlist, from 10% profit; 5% for wished items |

## Main settings

These are the ones worth knowing.

| Setting | Default | Description |
|---|---|---|
| `wishlist` | `{}` | What you want and how many to own: `{"TO-55": 1}`, or `{"TO-55": Wish(quantity=1, priority=5)}` to go for it first |
| `keep` | `[]` | Never give these |
| `reserve` | `{}` | Always keep this many: `{"LAV-AD": 2}` |
| `avoid` | `[]` | Never take these |
| `min_profit_percent` | `0` | Profit every trade needs. A negative number allows that much loss |
| `give_first` | `[]` | What to pay with first: `["weapons", "vehicles", "skins"]` |
| `medal_percent` | `0` | Share of the price to pay in medals. At 100 your cheapest skin that is neither Legendary nor Mythic goes along |
| `sell` | `[]` | What to sell when they offer only medals |
| `accept_gifts` | `True` | Take offers worth far more than all you have. `False` declines them at once |
| `just_profit` | `False` | Also trade items you did not wish for, for profit |
| `collect_vehicles` | `False` | Also look for [vehicles you do not own yet](#growing-a-collection), paying with spare copies only |
| `collect_weapons` | `False` | The same for weapons |
| `protect_top` | `3` | Your most valuable vehicles, this many, are given only for wished items. `0` protects none |
| `auto_incoming` | `True` | Trade by itself when they asked you. `False` only gives advice |
| `test_mode` | `False` | Do everything but press ready |

### Growing a collection

`collect_vehicles` and `collect_weapons` work without a wishlist: the bot asks players for
items you do not own yet, and offers for them when somebody asks you. It pays with spare
copies only. The last copy of an item is never given for them, not even if you put it in by
hand. Items from the wishlist go first and follow the usual rules.

```python
from wttd import BotSettings

settings = BotSettings.create(collect_vehicles=True)
```

It differs from `just_profit`, which trades for any item in demand, asks for 10% profit and
may give a last copy of anything but your best vehicles.

To press ready yourself, turn `test_mode` on: the bot does everything else.

### Leaving the bot alone

The defaults are made for hours without you. No trade is at a loss, your three best vehicles
go only for something from the wishlist, and prices are checked again right before ready.
Add what you never want to lose to `keep`: it is not given for anything.

With three vehicles or fewer and `just_profit`, lower `protect_top`, or there is nothing to
trade with.

## Fine-tuning

Change these only if you miss something.

### What to take

| Setting | Default | Description |
|---|---|---|
| `accept_rarities` | `[]` | Take only these rarities, such as `["Mythic"]`. Empty takes all. Wished items always pass |
| `accept_types` | `[]` | Take only these sections: `vehicles`, `weapons`, `skins`. Empty takes all. Wished items always pass |
| `accept_unrated` | `True` | Take items with a demand of 0, which the website has not rated |
| `gift_below_percent` | `50` | It is a gift if all you may give is worth less than this percent of it |

### Your offer

| Setting | Default | Description |
|---|---|---|
| `start_profit_percent` | `15` | Profit the first offer asks for at most |
| `max_offer_items` | `12` | Most items on your side, counting every copy |
| `min_offer_percent` | `70` | Make no offer below this percent of the most you would pay |
| `raise_percent` | `3` | How much more to give the same player after a refusal |
| `pay_for_extra_copies` | `False` | Pay for every copy they put in, beyond the number you want |
| `pay_for_extras` | `False` | If they put in something valuable you did not ask for and do not accept within 20 seconds, make a fair offer for it too. Otherwise it is only a bonus |
| `just_profit_percent` | `10` | Profit needed for items you did not wish for |

### Junk and random skins

| Setting | Default | Description |
|---|---|---|
| `reject_junk` | `False` | Decline any trade with junk in it. Otherwise junk counts as nothing |
| `junk_value_below` | `50` | Junk is cheaper than this ... |
| `junk_demand_below` | `2` | ... and has a demand below this |
| `cheap_skin_below` | `50` | A skin below this is junk whatever its demand |
| `limit_skins` | `True` | Do not let random skins carry a trade |
| `small_trade_items` | `4` | Up to this many items, half may be random skins |
| `max_skin_percent` | `25` | In a larger trade, this percent of the items |
| `vehicle_cover_percent` | `90` | The rest must be worth this percent of what you give |
| `min_vehicle_demand` | `3` | Least demand of a vehicle next to random skins in a small trade |

Legendary, Mythic and wished items are never junk or random skins.

### Demand and many small items

| Setting | Default | Description |
|---|---|---|
| `use_demand` | `True` | Ask for more profit when you lose demand |
| `demand_penalty_percent` | `5` | How much more, per point of demand |
| `demand_gain_discount_percent` | `0` | How much less, at most, when you gain demand. It can turn an even trade into a small loss |
| `split_penalty_percent` | `2` | Extra profit per item you get beyond the number you give |

### Losses

| Setting | Default | Description |
|---|---|---|
| `allow_loss` | `False` | Allow a small loss to get a wished item |
| `max_loss_percent` | `5` | At most this percent of what you give |
| `max_loss_value` | `500` | At most this many medals. `None` for no limit |
| `max_session_loss` | `1000` | Most medals to lose within 24 hours, however a loss came to be allowed. `None` for no limit |

### Doubtful trades

Both checks are off by default, so a huge win is taken at once.

| Setting | Default | Description |
|---|---|---|
| `max_profit_percent` | `None` | Doubt a profit above this |
| `max_price_swing_percent` | `None` | Doubt an item whose price is this far from the usual one of the last 30 days |
| `allow_review` | `False` | Ask you about a doubtful trade. Otherwise it is declined |

### Players and time

| Setting | Default | Description |
|---|---|---|
| `player_cooldown` | `300` | Seconds to leave a player alone after a request or a failed trade |
| `max_refusals` | `3` | Refusals in a row after which a player is not asked for that item for an hour |
| `settle_time` | `2` | Seconds of quiet before a changed window is judged |
| `item_timeout` | `90` | Seconds for placing items, on either side |
| `ready_timeout` | `120` | Seconds they may think after you are ready |

## BotSettings.create

```py
BotSettings.create(profile: Profile | str = "balanced", **settings) -> BotSettings
```

Takes every setting of this page side by side. A misspelled name is an error, never
silently ignored:

```python
from wttd import BotSettings

try:
    BotSettings.create(min_proft_percent=5)
except ValueError as error:
    print(error)
```

```text
unknown setting: min_proft_percent; did you mean min_profit_percent?
```

In [JSON](json.md#settings) the settings are the same flat object, with `profile` as one
more field.

## TradeRules

[`decide_trade`](client/decide_trade.md) and [`suggest_offer`](client/suggest_offer.md)
have no bot around them and take only the rules of a trade:

```python
from wttd import TradeRules, WttdClient

rules = TradeRules(min_profit_percent=10)

with WttdClient() as wttd:
    print(wttd.decide_trade({"BTR-80": 3}, {"Bob Semple": 1}, rules=rules).action)
```

```text
accept
```

`BotSettings` holds them as `settings.rules`. These settings belong to the bot itself and
are not part of `TradeRules`: `auto_incoming`, `collect_vehicles`, `collect_weapons`,
`pay_for_extra_copies`, `pay_for_extras`, `protect_top`, `just_profit`, `just_profit_percent`, `player_cooldown`,
`max_refusals`, `max_session_loss`, `test_mode` and the three times.
