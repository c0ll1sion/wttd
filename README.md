<div align="center">

# wttd

**Know what a War Tycoon trade is worth before you press ready.**

Prices, verdicts and trade bot logic on top of [wttd.trade](https://wttd.trade).

[![CI](https://github.com/c0ll1sion/wttd/actions/workflows/ci.yml/badge.svg)](https://github.com/c0ll1sion/wttd/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

[Install](#install) · [Quick start](#quick-start) · [Trade bot](#trade-bot) ·
[Settings](docs/settings.md) · [Documentation](docs/README.md)

</div>

```console
$ wttd trade --give "B-1R Regional" --give "Leopard 2A-RC" --give "LAV-AD" \
             --receive "F-35G Lightning II"
give     4474
receive  5100
profit   +626 (+14.0%)
verdict  Profit
```

wttd reads community prices, demand and price history from wttd.trade and answers the
questions every trader has:

- **Is this a win?** The same numbers and verdicts as the calculator on the website.
- **Should I take it?** Accept or decline under your own rules, always with the reason.
- **What do I give for it?** The best offer from your inventory, spare copies first.
- **Can it trade for me?** Whom to ask, what to put in, when to press ready.

You only say what you want. By default it never trades at a loss, does not fall for a pile
of cheap skins, and takes a huge win at once.

## Install

```bash
pip install git+https://github.com/c0ll1sion/wttd.git
```

Needs Python 3.11 or newer and Git. No account, no API key.

## Quick start

In the terminal:

```bash
wttd item "F-35G Lightning II"
wttd search gold
wttd watch
```

In Python:

```python
from wttd import WttdClient

inventory = {"B-1R Regional": 1, "Ekranoplan": 1, "Leopard 2A-RC": 2, "LAV-AD": 3}

with WttdClient() as wttd:
    decision = wttd.decide_trade(give={"Leopard 2A-RC": 1}, receive={"LAV-AD": 2})
    print(decision.action, decision.trade.profit)

    plan = wttd.suggest_offer(inventory, receive={"F-35G Lightning II": 1})
    print(plan.give)
```

```text
accept 48
{'B-1R Regional': 1, 'Leopard 2A-RC': 1, 'LAV-AD': 1}
```

## Trade bot

The bot decides, your script acts. It works for trades you start and for trades you are
asked into.

```python
from wttd import BotSettings, PriceBook, TradeBot, WttdClient

settings = BotSettings.create(wishlist={"F-35G Lightning II": 1})
inventory = {"B-1R Regional": 1, "Ekranoplan": 1, "Leopard 2A-RC": 2, "LAV-AD": 3}

with WttdClient() as wttd:
    bot = TradeBot(PriceBook(wttd), settings)
    step = bot.open("Bob", inventory, target="F-35G Lightning II")
    print(step.command, step.give)
```

```text
place {'B-1R Regional': 1, 'Leopard 2A-RC': 1, 'LAV-AD': 1}
```

[TradeBot](docs/bot/README.md) shows a whole trade from the request to the end. Scripts in
other languages use the same bot through [JSON lines](docs/json.md).

## Settings

A wishlist is enough. If you trade differently, pick a profile and change what you like:

```python
from wttd import BotSettings

settings = BotSettings.create(
    "careful", wishlist={"F-35G Lightning II": 1}, keep=["TO-55"]
)
```

| Profile | For whom |
|---|---|
| `balanced` | Everybody: any trade without a loss |
| `careful` | Wants a profit and asks you when a price looks odd |
| `collector` | Gets the wishlist sooner, for a small loss if it has to |
| `flipper` | Trades anything that makes money |

[All settings](docs/settings.md)

## Development

```bash
git clone https://github.com/c0ll1sion/wttd.git
cd wttd
uv sync
uv run ruff check .
uv run mypy
uv run python -m unittest
```

The tests are offline and also run every example of the documentation.

> [!WARNING]
> wttd only reads wttd.trade and never touches the game. Scripts that automate Roblox break
> its Terms of Use and can get your account and inventory banned.

---

<div align="center">

[MIT](LICENSE) · Not affiliated with WTTD or Roblox

</div>
