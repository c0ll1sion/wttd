# JSON interface

The whole library for scripts in any language. Start `wttd auto` once and keep it running:
it remembers the trade, the refusals and the prices. To keep them after a restart, add
`--prices prices.json --memory memory.json`. Write one JSON object per line to its
standard input and read one line back.

In Python the same is `JsonApi`:

```python
from wttd import JsonApi, WttdClient

with WttdClient() as wttd:
    api = JsonApi(wttd)
    answer = api.handle({"give": {"Leopard 2A-RC": 1}, "receive": {"LAV-AD": 2}})
    if answer["ok"]:
        print(answer["result"]["action"], answer["result"]["trade"]["profit"])
    else:
        print(answer["error"]["message"])
```

```text
accept 48
```

## Answers

Every answer is built the same way:

| Field | Description |
|---|---|
| `ok` | `true` if the request was carried out |
| `op` | The request it answers |
| `id` | The `id` you sent, a number or a text, or `null`. Use it to match answers to requests |
| `result` | The answer, if `ok` is `true` |
| `error` | [What went wrong](#errors), if `ok` is `false` |

`result` has the same names as in Python, and always all of them: `null`, `[]` or `{}`
where there is nothing. Numbers have at most two decimals.

| `op` | `result` |
|---|---|
| `choose`, `open`, `update`, `offers`, `another_offer`, `review` | A [`Step`](types.md#step). Do what `command` says |
| `decide`, `suggest` | A [`Decision`](types.md#decision). `action` is the verdict |
| `confirm`, `finish`, `load`, `close`, `settings` | Described below |

## Requests

| `op` | What it does |
|---|---|
| [`settings`](#settings) | Sets the settings |
| [`load`](#load) | Fetches prices ahead of time |
| [`choose`](#choose) | Picks whom to ask |
| [`open`](#open) | Starts a trade |
| [`offers`](#offers) | Lists other offers to pick from |
| [`another_offer`](#another_offer) | Replaces your offer with a different one |
| [`update`](#update) | Reports the window, gets the next step |
| [`confirm`](#confirm) | Checks once more before ready |
| [`review`](#review) | Passes the user's answer |
| [`finish`](#finish) | Records a completed trade |
| [`close`](#close) | Forgets the trade |
| [`decide`](#decide) | Judges one trade, without a session |
| [`suggest`](#suggest) | Builds one offer, without a session |

The requests below follow each other in one session. In long answers only the fields that
matter are shown.

## settings

| Field | Required | Description |
|---|---|---|
| `settings` | Yes | Every [setting](settings.md) in one flat object, and `profile` |

```json
{"op": "settings", "id": 1, "settings": {"profile": "balanced", "wishlist": {"F-35G Lightning II": 1}, "settle_time": 0}}
```

```json
{"ok": true, "op": "settings", "id": 1, "result": {"wishlist": {"F-35G Lightning II": {"quantity": 1, "priority": 0}}, "min_profit_percent": 0, "settle_time": 0}}
```

Returns every setting as it is now. The same object can be sent back as `settings`.

A wish with a priority is written as `{"TO-55": {"quantity": 1, "priority": 5}}`.

## load

| Field | Required | Description |
|---|---|---|
| `names` | No | Item names, at most 500. Without them, the next part of the whole price list |
| `max_age` | No | Seconds after which a price is fetched again. Default 3600 |

```json
{"op": "load", "names": ["F-35G Lightning II", "Ekranoplan", "F-35Z"]}
```

```json
{"ok": true, "op": "load", "id": null, "result": {"unknown": ["F-35Z"], "done": true}}
```

Without `names` an answer takes about two seconds. Repeat the request until `done` is `true`;
the whole list takes about twenty seconds. This is optional: `choose` and `open` load what
they need in the same way and answer `loading_prices` meanwhile.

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
{"ok": true, "op": "choose", "id": null, "result": {"command": "request", "reason": "target", "player": "Bob", "targets": ["F-35G Lightning II"]}}
```

## open

| Field | Required | Description |
|---|---|---|
| `player` | Yes | The other player |
| `inventory` | Yes | Everything you own |
| `target` | No | What you asked for, a name or the list `targets` of `choose`. Leave it out if they asked you |
| `medals` | No | Medals you have |

```json
{"op": "open", "player": "Bob", "target": "F-35G Lightning II", "inventory": {"Ekranoplan": 1, "Leopard 2A-RC": 2}}
```

```json
{"ok": true, "op": "open", "id": null, "result": {"command": "place", "reason": "offer", "trade_id": "9f1c2a7b", "revision": 0, "player": "Bob", "targets": ["F-35G Lightning II"], "give": {"Ekranoplan": 1, "Leopard 2A-RC": 1}, "give_medals": 0}}
```

## offers

| Field | Required | Description |
|---|---|---|
| `trade_id` | No | Id of the trade |

```json
{"op": "offers", "trade_id": "9f1c2a7b"}
```

```json
{"ok": true, "op": "offers", "id": null, "result": {"command": "wait", "reason": "ok", "options": [{"action": "offer", "reason": "ok", "items": [], "suggestions": [], "trade": {"given": 3900, "received": 5100, "profit": 1200, "profit_percent": 30.77, "verdict": "Profit"}, "required_percent": 0, "give_demand": 3.7, "receive_demand": 5.4, "give": {"Ekranoplan": 1}, "give_medals": 0, "skipped": []}]}}
```

Changes nothing. `options` holds up to three decisions, each with `give` and `trade.profit`:
enough for a button with a menu.

## another_offer

| Field | Required | Description |
|---|---|---|
| `option` | No | Number of the option from `offers`, counting from 0. Without it the bot picks |
| `trade_id` | No | Id of the trade |

```json
{"op": "another_offer", "trade_id": "9f1c2a7b"}
```

```json
{"ok": true, "op": "another_offer", "id": null, "result": {"command": "place", "reason": "offer", "give": {"Ekranoplan": 1}}}
```

Answers `place` with a different offer, or `wait` with the reason `no_more_offers` when the
last one stays.

## update

| Field | Required | Description |
|---|---|---|
| `give`, `receive` | Yes | Both sides, as `{name: quantity}` |
| `give_medals`, `receive_medals` | No | Medals on both sides |
| `trade_id` | No | Id of the trade. If another one is open, the error is `outdated_trade` |

```json
{"op": "update", "trade_id": "9f1c2a7b", "give": {"Ekranoplan": 1}, "receive": {"F-35G Lightning II": 1}}
```

```json
{"ok": true, "op": "update", "id": null, "result": {"command": "ready", "reason": "ok", "trade_id": "9f1c2a7b", "revision": 1, "decision": {"action": "accept", "reason": "ok", "trade": {"given": 3900, "received": 5100, "profit": 1200, "profit_percent": 30.77, "verdict": "Profit"}}}}
```

Every answer about an open trade also has `view`, both sides with prices and the profit as the
window is right now:

```json
{"op": "update", "give": {"Ekranoplan": 1}, "receive": {"F-35G Lightning II": 1}}
```

```json
{"ok": true, "op": "update", "id": null, "result": {"view": {"give": [{"name": "Ekranoplan", "quantity": 1, "value": 3900, "demand": 3.7, "total": 3900}], "receive": [{"name": "F-35G Lightning II", "quantity": 1, "value": 5100, "demand": 5.4, "total": 5100}], "give_medals": 0, "receive_medals": 0, "trade": {"given": 3900, "received": 5100, "profit": 1200, "profit_percent": 30.77, "verdict": "Profit"}}}}
```

`decision` is the judgement behind the step, `null` until a changed window is judged again. For `advise`, `options` holds a list of
decisions.

## confirm

| Field | Required | Description |
|---|---|---|
| `trade_id`, `revision` | Yes | From the `ready` answer |
| `give`, `receive` | Yes | The window at this moment |
| `give_medals`, `receive_medals` | No | Medals on both sides |

```json
{"op": "confirm", "trade_id": "9f1c2a7b", "revision": 1, "give": {"Ekranoplan": 1}, "receive": {"F-35G Lightning II": 1}}
```

```json
{"ok": true, "op": "confirm", "id": null, "result": {"confirmed": true}}
```

Press ready only on `true`.

## review

| Field | Required | Description |
|---|---|---|
| `trade_id`, `revision` | Yes | From the `ask_user` answer |
| `accept` | Yes | `true` or `false` |

```json
{"op": "review", "trade_id": "9f1c2a7b", "revision": 0, "accept": true}
```

```json
{"ok": true, "op": "review", "id": null, "result": {"command": "wait", "reason": "outdated"}}
```

Nothing was asked here, so the answer changes nothing.

## finish

| Field | Required | Description |
|---|---|---|
| `inventory` | Yes | Everything you own after the trade |
| `trade_id` | No | Id of the trade |

```json
{"op": "finish", "trade_id": "9f1c2a7b", "inventory": {"Leopard 2A-RC": 2, "F-35G Lightning II": 1}}
```

```json
{"ok": true, "op": "finish", "id": null, "result": {"wishlist": {}, "session_loss": 0}}
```

## close

| Field | Required | Description |
|---|---|---|
| `trade_id` | No | Id of the trade |

```json
{"op": "close"}
```

```json
{"ok": true, "op": "close", "id": null, "result": {"closed": false}}
```

`closed` is `false` if no trade was open.

## decide

| Field | Required | Description |
|---|---|---|
| `give`, `receive` | Yes | Both sides |
| `give_medals`, `receive_medals` | No | Medals on both sides |
| `settings` | No | Settings for this request only. Without them, those of the session |
| `inventory` | No | Everything you own |

```json
{"op": "decide", "give": {"Leopard 2A-RC": 1}, "receive": {"LAV-AD": 2}, "settings": {"min_profit_percent": 10}}
```

```json
{"ok": true, "op": "decide", "id": null, "result": {"action": "decline", "reason": "low_profit", "trade": {"given": 700, "received": 748, "profit": 48, "profit_percent": 6.86, "verdict": "Profit"}, "required_percent": 12}}
```

## suggest

| Field | Required | Description |
|---|---|---|
| `inventory` | Yes | Everything you own |
| `receive` | Yes | What you want |
| `receive_medals` | No | Medals they add |
| `settings` | No | Settings for this request only. Without them, those of the session |
| `tried` | No | List of offers already shown |
| `medals` | No | Medals you have |

```json
{"op": "suggest", "inventory": {"BTR-80": 5}, "receive": {"Bob Semple": 1}}
```

```json
{"ok": true, "op": "suggest", "id": null, "result": {"action": "offer", "reason": "ok", "give": {"BTR-80": 3}, "trade": {"given": 150, "received": 197, "profit": 47, "profit_percent": 31.33, "verdict": "Profit"}}}
```

## Errors

A request that cannot be handled approves nothing:

```json
{"op": "opne", "id": 2}
```

```json
{"ok": false, "op": "opne", "id": 2, "error": {"code": "invalid_request", "message": "unknown op: 'opne'", "suggestions": []}}
```

| `code` | Meaning |
|---|---|
| `invalid_json` | The line is not JSON |
| `invalid_request` | A field is missing, unknown or has a wrong value |
| `outdated_trade` | The request is about a trade that is no longer open |
| `item_not_found` | There is no such item. `suggestions` holds similar names |
| `ambiguous_item` | Several items have this name. `suggestions` holds their ids |
| `unpriced_item` | The item has no price |
| `rate_limited` | The website asks to slow down |
| `website_error` | The website does not answer, or not properly |

`message` is for people and may change; programs should look at `code`.

If `wttd auto` does not answer, ask again a couple of times, then decline.
