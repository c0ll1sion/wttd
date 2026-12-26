# JSON interface

The whole library for scripts in any language. Start `wttd auto` once and keep it running:
it remembers the trade, the refusals and the prices. Write one JSON object per line to its
standard input and read one line back.

In Python the same is `JsonApi`:

```python
from wttd import JsonApi, WttdClient

with WttdClient() as wttd:
    api = JsonApi(wttd)
    answer = api.handle({"give": {"Leopard 2A-RC": 1}, "receive": {"LAV-AD": 2}})
    print(answer["action"], answer["profit"])
```

```text
accept 48
```

| `op` | What it does |
|---|---|
| [`settings`](#settings) | Sets the settings |
| [`load`](#load) | Fetches prices ahead of time |
| [`choose`](#choose) | Picks whom to ask |
| [`open`](#open) | Starts a trade |
| [`update`](#update) | Reports the window, gets the next step |
| [`confirm`](#confirm) | Checks once more before ready |
| [`review`](#review) | Passes the user's answer |
| [`finish`](#finish) | Records a completed trade |
| [`close`](#close) | Forgets the trade |
| [`decide`](#decide) | Judges one trade, without a session |
| [`suggest`](#suggest) | Builds one offer, without a session |

The requests below follow each other in one session. Answers are shortened to the fields
that matter.

## settings

| Field | Required | Description |
|---|---|---|
| `settings` | Yes | Every [setting](settings.md) in one flat object, and `profile` |

```json
{"op": "settings", "settings": {"profile": "balanced", "wishlist": {"F-35G Lightning II": 1}, "settle_time": 0}}
```

```json
{"ok": true}
```

A wish with a priority is written as `{"TO-55": {"quantity": 1, "priority": 5}}`.

## load

| Field | Required | Description |
|---|---|---|
| `names` | Yes | Item names, at most 500 |
| `max_age` | No | Seconds after which a price is fetched again. Default 3600 |

```json
{"op": "load", "names": ["F-35G Lightning II", "Ekranoplan", "F-35Z"]}
```

```json
{"unknown": ["F-35Z"]}
```

## choose

| Field | Required | Description |
|---|---|---|
| `players` | Yes | What every player owns, at most 100 players |
| `inventory` | Yes | Everything you own |
| `medals` | No | Medals you have |

```json
{"op": "choose", "players": {"Bob": {"F-35G Lightning II": 1}}, "inventory": {"Ekranoplan": 1, "Leopard 2A-RC": 2}}
```

```json
{"command": "request", "reason": "target", "player": "Bob", "targets": ["F-35G Lightning II"]}
```

## open

| Field | Required | Description |
|---|---|---|
| `player` | Yes | The other player |
| `inventory` | Yes | Everything you own |
| `target` | No | The item you asked for. Leave it out if they asked you |
| `medals` | No | Medals you have |

```json
{"op": "open", "player": "Bob", "target": "F-35G Lightning II", "inventory": {"Ekranoplan": 1, "Leopard 2A-RC": 2}}
```

```json
{"command": "place", "reason": "offer", "trade": "9f1c2a7b", "revision": 0, "player": "Bob", "targets": ["F-35G Lightning II"], "give": {"Ekranoplan": 1, "Leopard 2A-RC": 1}, "give_medals": 0}
```

## update

| Field | Required | Description |
|---|---|---|
| `give`, `receive` | Yes | Both sides, as `{name: quantity}` |
| `give_medals`, `receive_medals` | No | Medals on both sides |
| `trade` | No | Id of the trade. An answer about another one is ignored |

```json
{"op": "update", "trade": "9f1c2a7b", "give": {"Ekranoplan": 1, "Leopard 2A-RC": 1}, "receive": {"F-35G Lightning II": 1}}
```

```json
{"command": "ready", "reason": "ok", "trade": "9f1c2a7b", "revision": 1, "verdict": {"action": "accept", "reason": "ok", "given": 4600, "received": 5100, "profit": 500}}
```

`verdict` is the decision behind the step. For `advise`, `options` holds a list of
decisions.

## confirm

| Field | Required | Description |
|---|---|---|
| `trade`, `revision` | Yes | From the `ready` answer |
| `give`, `receive` | Yes | The window at this moment |
| `give_medals`, `receive_medals` | No | Medals on both sides |

```json
{"op": "confirm", "trade": "9f1c2a7b", "revision": 1, "give": {"Ekranoplan": 1, "Leopard 2A-RC": 1}, "receive": {"F-35G Lightning II": 1}}
```

```json
{"confirmed": true}
```

Press ready only on `true`.

## review

| Field | Required | Description |
|---|---|---|
| `trade`, `revision` | Yes | From the `ask_user` answer |
| `accept` | Yes | `true` or `false` |

```json
{"op": "review", "trade": "9f1c2a7b", "revision": 0, "accept": true}
```

```json
{"command": "wait", "reason": "outdated"}
```

Nothing was asked here, so the answer changes nothing.

## finish

| Field | Required | Description |
|---|---|---|
| `inventory` | Yes | Everything you own after the trade |
| `trade` | No | Id of the trade |

```json
{"op": "finish", "trade": "9f1c2a7b", "inventory": {"Leopard 2A-RC": 1, "F-35G Lightning II": 1}}
```

```json
{"wishlist": {}}
```

## close

| Field | Required | Description |
|---|---|---|
| `trade` | No | Id of the trade |

```json
{"op": "close"}
```

```json
{"ok": true}
```

## decide

| Field | Required | Description |
|---|---|---|
| `give`, `receive` | Yes | Both sides |
| `give_medals`, `receive_medals` | No | Medals on both sides |
| `settings` | No | Settings for this request only |
| `inventory` | No | Everything you own |

```json
{"op": "decide", "give": {"Leopard 2A-RC": 1}, "receive": {"LAV-AD": 2}, "settings": {"min_profit_percent": 10}}
```

```json
{"action": "decline", "reason": "low_profit", "given": 700, "received": 748, "profit": 48, "required_percent": 10.0, "verdict": "Profit"}
```

## suggest

| Field | Required | Description |
|---|---|---|
| `inventory` | Yes | Everything you own |
| `receive` | Yes | What you want |
| `receive_medals` | No | Medals they add |
| `settings` | No | Settings for this request only |
| `tried` | No | List of offers already shown |
| `medals` | No | Medals you have |

```json
{"op": "suggest", "inventory": {"BTR-80": 5}, "receive": {"Bob Semple": 1}}
```

```json
{"action": "offer", "reason": "ok", "give": {"BTR-80": 3}, "given": 150, "received": 197}
```

## Errors

A request that cannot be handled approves nothing:

```json
{"op": "opne"}
```

```json
{"action": "error", "command": "wait", "error": "unknown op: 'opne'"}
```

If `wttd auto` does not answer, ask again a couple of times, then decline.
