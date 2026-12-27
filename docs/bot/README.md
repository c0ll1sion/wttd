# TradeBot

Runs one trade at a time for your script: whom to ask, what to put in, when to press
ready. It never touches the game: your script reports what it sees and does what the bot
answers.

```py
TradeBot(prices: PriceBook, settings: BotSettings | None = None, *, log=None, memory=None)
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `prices` | `PriceBook` | Yes | [Price cache](../prices/README.md) to judge with |
| `settings` | `BotSettings` | No | [Settings](../settings.md). The defaults suit most traders |
| `log` | callable | No | Gets a record of every request, offer, verdict and outcome. By default they go to the `wttd.trade` logger as JSON |
| `memory` | path | No | JSON file that keeps cooldowns, refusals and losses between runs. Without it a restart forgets them |

## A whole trade

`settle_time=0` only keeps the example short; leave it out in a real script.

```python
from wttd import BotSettings, Command, PriceBook, TradeBot, TradeWindow, WttdClient

settings = BotSettings.create(wishlist={"F-35G Lightning II": 1}, settle_time=0)
inventory = {"B-1R Regional": 1, "Ekranoplan": 1, "Leopard 2A-RC": 2, "LAV-AD": 3}
players = {"Bob": {"F-35G Lightning II": 1}, "Ann": {"Money": 4}}

with WttdClient() as wttd:
    bot = TradeBot(PriceBook(wttd), settings)

    step = bot.choose(players, inventory)
    print(step.command, step.player, step.targets)

    step = bot.open("Bob", inventory, target=step.targets)
    print(step.command, step.give)
    mine = step.give

    step = bot.update(TradeWindow(give=mine))
    print(step.command, step.reason)

    window = TradeWindow(give=mine, receive={"F-35G Lightning II": 1})
    step = bot.update(window)
    print(step.command, step.decision.trade.profit)

    if step.command is Command.READY and bot.confirm(step.revision, window):
        print("press ready")

    print("still wanted:", bot.finish({"Ekranoplan": 1, "F-35G Lightning II": 1}))
```

```text
request Bob ('F-35G Lightning II',)
place {'B-1R Regional': 1, 'Leopard 2A-RC': 1, 'LAV-AD': 1}
wait waiting_for_item
ready 626
press ready
still wanted: {}
```

## Methods

| Method | When to call it |
|---|---|
| [`choose`](choose.md) | You are free and want to trade |
| [`open`](open.md) | A trade window opened |
| [`update`](update.md) | The window changed, and about twice a second |
| [`another_offer`](another_offer.md) | The user or the other player wants a different offer |
| [`offers`](offers.md) | The user wants to see several offers and pick one |
| [`confirm`](confirm.md) | Right before pressing ready |
| [`review`](review.md) | The user answered a question of the bot |
| [`finish`](finish.md) | The trade went through |
| [`close`](close.md) | The other player left or declined |
| [`configure`](configure.md) | The user changed the settings |

| Property | Description |
|---|---|
| `trade_id` | Id of the open trade, or `None` |
| `wishlist` | What is still wanted |
| `session_loss` | Medals lost in the last 24 hours. Profits do not make up for them |

## What to show

Every step of an open trade has a [`view`](../types.md#tradeview): both sides with the price
and the demand of every item, and the profit of the window as it is right now. Draw it
after each answer, and it never disappears or shows an old number.

`step.decision` is the verdict of the bot. It is `None` from a change of the window until the
window is quiet and judged again.

## What your script does

| `step.command` | Do this |
|---|---|
| `request` | Send a trade request to `step.player` |
| `place` | Make your side exactly `step.give` and `step.give_medals` |
| `wait` | Nothing. Report the window again shortly. |
| `ready` | Call [`confirm`](confirm.md), and press ready only if it returns `True` |
| `ask_user` | Ask the user and pass the answer to [`review`](review.md) |
| `advise` | Show `step.options`. The user makes every move |
| `decline` | Decline the trade |
| `idle` | Nothing, there is no trade |

> [!IMPORTANT]
> Press nothing on any other answer, or on none at all.

The methods can be called from several threads.
