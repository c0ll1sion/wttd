# Command line

Installing the package adds the command `wttd`.

| Command | What it does |
|---|---|
| [`wttd trade`](#wttd-trade) | Counts a trade |
| [`wttd item`](#wttd-item) | Shows one item |
| [`wttd search`](#wttd-search) | Finds items by a text |
| [`wttd worth`](#wttd-worth) | Shows items around a price |
| [`wttd top`](#wttd-top) | Shows the five most expensive items |
| [`wttd history`](#wttd-history) | Shows how a price changed |
| [`wttd updates`](#wttd-updates) | Shows the latest price changes |
| [`wttd watch`](#wttd-watch) | Follows price changes |
| [`wttd auto`](#wttd-auto) | Answers JSON requests of another program |

Every command also takes `--json`, `--timeout SECONDS` and `--user-agent TEXT`.

With `--json` the answer is one line, `{"ok": true, "result": ...}`, with the fields of the
[types](types.md). An error is `{"ok": false, "error": ...}` with a
[code](json.md#errors). `wttd watch` prints one such line per price change.

```console
$ wttd item "LAV-AD" --json
{"ok": true, "result": {"id": "vehicles-307", "name": "LAV-AD", "description": "", "type": "vehicles", "rarity": "Legendary", "value": 374, "raw_value": "374", "robux_price": null, "demand": 5.1, "year": null, "limited": false, "animated": false, "bullet_vfx": false}}
```

Exit codes: `0` success, `1` request or lookup error, `2` wrong usage, `130` stopped with
Ctrl+C.

## wttd trade

| Option | Description |
|---|---|
| `--give NAME[:QTY]` | What you give. Repeat it for several items |
| `--receive NAME[:QTY]` | What you get. Repeat it for several items |
| `--give-medals N`, `--receive-medals N` | Medals on each side |

```console
$ wttd trade --give "Leopard 2A-RC" --receive "LAV-AD:2" --receive-medals 100
give     700
receive  838
profit   +138 (+19.7%)
verdict  Profit
```

## wttd item

```console
$ wttd item "F-35G Lightning II"
id           vehicles-362
name         F-35G Lightning II
description  
type         vehicles
rarity       Legendary
value        5100.0
raw_value    5.1k
robux_price  999
demand       5.4
year         -
limited      False
animated     False
bullet_vfx   False
```

## wttd search

```console
$ wttd search gold
NAME             VALUE    ROBUX  RARITY      DEMAND
Gold Rush           39        -  Limited     7.4
Gold Ore            34        0  Epic        1.9
Black Gold           3        0  Legendary   0.7
```

## wttd worth

`--at-most` shows the same price or lower, `--at-least` the same price or higher.

```console
$ wttd worth "Leopard 2A-RC" --at-least
NAME                       VALUE    ROBUX  RARITY      DEMAND
B-1R Regional               3.4k     1199  Mythic      6.1
Ekranoplan                  3.9k     1499  Mythic      3.7
F-35G Lightning II          5.1k      999  Legendary   5.4
TO-55                       5.3k     1499  Mythic      3.3
TOS-01 Buratino            11.2k     1299  Mythic      7.4
AH-64 Apache Longbow       13.2k     1299  Mythic      7.9
BMD-4M                     15.5k     1299  Mythic      6.1
F-117N Seahawk             16.0k     1299  Mythic      7.3
Independence X             17.3k     2499  Mythic      9
```

## wttd top

`--by robux` ranks by the price in Robux.

```console
$ wttd top
NAME                       VALUE    ROBUX  RARITY      DEMAND
Independence X             17.3k     2499  Mythic      9
F-117N Seahawk             16.0k     1299  Mythic      7.3
BMD-4M                     15.5k     1299  Mythic      6.1
AH-64 Apache Longbow       13.2k     1299  Mythic      7.9
TOS-01 Buratino            11.2k     1299  Mythic      7.4
```

## wttd history

`--range` is `today`, `5days`, `30days` (default), `year` or `alltime`.

```console
$ wttd history "F-35G Lightning II"
2026-12-19 10:00Z  5100
2026-12-21 08:30Z  5200
2026-12-23 12:00Z  5100
low 5100, high 5200, last 5100
```

## wttd updates

`-n` is how many, from 1 to 20.

```console
$ wttd updates -n 2
2026-12-26 10:00Z  BTR-80: 50 -> 49 (-2.0%)
2026-12-26 10:00Z  Bob Semple: 196 -> 197 (+0.5%)
```

## wttd watch

```bash
wttd watch --interval 60
```

Prints nothing until a price changes. Stop it with Ctrl+C.

## wttd auto

```bash
wttd auto --prices prices.json --memory memory.json --log trades.jsonl
```

Reads one JSON request per line and answers each with one line. See
[JSON interface](json.md).

| Option | Description |
|---|---|
| `--prices FILE` | Keeps prices between runs |
| `--memory FILE` | Keeps cooldowns, refusals and losses between runs. Without it a restart forgets them |
| `--log FILE` | Appends the trade log here instead of standard error |
