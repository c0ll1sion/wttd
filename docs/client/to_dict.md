# to_dict

Turns any [model](../types.md#models) of the library into plain data for `json.dumps`.

```py
to_dict(model: object) -> dict[str, Any]
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `model` | a model | Yes | An item, a decision, a step, settings or another model |

**Returns** a dictionary with the names of the attributes as keys. All of them are always
there, `None` where there is nothing. Numbers have at most two decimals, times are in ISO
8601. `BotSettings` become one flat object, as
[`create`](../settings.md#botsettingscreate) takes them.

**Raises** `TypeError` if `model` is not a model.

## Example

```python
import json

from wttd import WttdClient, to_dict

with WttdClient() as wttd:
    result = wttd.evaluate_trade({"Leopard 2A-RC": 1}, {"LAV-AD": 2})
    print(json.dumps(to_dict(result), indent=2))
```

```text
{
  "given": 700,
  "received": 748,
  "profit": 48,
  "profit_percent": 6.86,
  "verdict": "Profit"
}
```
