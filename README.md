<div align="center">

# wttd

**Know what a War Tycoon trade is worth before you press ready.**

Unofficial Python client, CLI and trade bot logic for [wttd.trade](https://wttd.trade).

[![CI](https://github.com/c0ll1sion/wttd/actions/workflows/ci.yml/badge.svg)](https://github.com/c0ll1sion/wttd/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

[Install](#install) · [Usage](#usage) · [Auto-trading](#auto-trading) · [Reference](docs/reference.md)

</div>

```console
$ wttd trade --give "B-1R Regional" --give "Leopard 2A-RC" --give "LAV-AD" \
             --receive "F-35G Lightning II"
give     4487
receive  5100
profit   +613 (+13.7%)
verdict  Profit
```

- **Values:** price, demand, rarity and price history of any item
- **Verdicts:** accept, decline or ask you, always with the reason
- **Offers:** what to give from your inventory for what you want
- **Auto-trading:** runs a trade step by step, or only advises when you are asked
- **Any language:** the same over JSON lines with `wttd auto`

## Install

```bash
pip install git+https://github.com/c0ll1sion/wttd.git
```

Needs Python 3.11+ and Git. No account or API key.

## Usage

```bash
wttd item "F-35G Lightning II"    # price, demand, rarity
wttd search gold                  # find an item
wttd watch                        # follow price changes
```

```python
from wttd import WttdClient

inventory = {"B-1R Regional": 1, "Ekranoplan": 1, "Leopard 2A-RC": 2, "LAV-AD": 3}

with WttdClient() as wttd:
    plan = wttd.suggest_offer(inventory, receive={"F-35G Lightning II": 1})
    print(plan.give)  # {'B-1R Regional': 1, 'Leopard 2A-RC': 1, 'LAV-AD': 1}
```

## Auto-trading

Say what you want. The bot tells your script what to do next.

```python
from wttd import BotSettings, PriceBook, TradeBot, TradeRules, WttdClient

settings = BotSettings(rules=TradeRules(wishlist={"F-35G Lightning II": 1}))
inventory = {"B-1R Regional": 1, "Ekranoplan": 1, "Leopard 2A-RC": 2, "LAV-AD": 3}

with WttdClient() as wttd:
    bot = TradeBot(PriceBook(wttd), settings)
    step = bot.open("Bob", inventory, "F-35G Lightning II")
    print(step.command, step.give)  # place {...}
```

| Command | Your script |
|---|---|
| `request` | sends a trade to the player |
| `place` | puts `give` on your side |
| `wait` | reports the window again shortly |
| `ready` | calls `confirm`, then presses ready |
| `ask_user` | asks you |
| `advise` | shows you the `options` |
| `decline` | declines the trade |

Profit, loss limits, demand, junk, skins, rarities and more are
[settings](docs/reference.md#settings).

> [!WARNING]
> wttd only reads wttd.trade and never touches the game. Scripts that automate
> Roblox break its Terms of Use and can get your account and inventory banned.

---

<div align="center">

MIT · Not affiliated with WTTD or Roblox

</div>
