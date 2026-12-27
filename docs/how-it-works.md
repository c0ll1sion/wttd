# How it works

## How a trade goes

**You ask.** The bot picks the player with [`choose`](bot/choose.md) and puts your items in
first. Then it waits until the item you asked for is in. Medals or other items that come
first are nothing to worry about.

**They ask.** The bot waits for their items. For a wished item it makes an offer; for
medals it offers items from `sell`; with `just_profit` it pays for anything that brings a
profit; with `collect_vehicles` or `collect_weapons` it pays for what you do not own yet with
spare copies. With `auto_incoming` off it only gives advice.

| What happens | What the bot does |
|---|---|
| They add something extra | Takes it as a bonus |
| You change your side by hand | Leaves it alone, and presses ready only if the trade is good |
| They put in two and you want one | Pays for one. With `pay_for_extra_copies` it pays for both, or declines if you cannot |
| They take the item out and put it back | Keeps its offer |
| They put in another wished item | Makes a new offer for what is there |
| The profit reaches 100% | Takes the window as it is |
| All you have is worth less than half of theirs | It is a gift: adds your cheapest skin and accepts |
| The wished item does not come | Declines after `item_timeout` |
| They do not press ready | Declines after `ready_timeout` |
| They keep adding and removing items | Declines after 5 minutes |
| They leave or let the time run out | Leaves them alone for 5 minutes, then offers a little more |
| An item has no price | Asks you, unless the trade pays without it |

With `pay_for_extras` the bot also makes a fair offer for something valuable you did not wish
for, if they do not accept within 20 seconds, and takes it back together with the item. Such
an offer leaves you at least `just_profit_percent` profit, never includes medals or your best
vehicles, and is made only for items with a rated demand and a steady price.

## How a trade is judged

A side is worth `price x quantity`. Medals you add cost all of them; of medals you receive
10% is lost to the fee. Then, in this order:

1. **Never taken:** items from `avoid`, and rarities or sections you do not accept.
2. **Never given:** `keep`, and copies inside `reserve` or your wishlist quantity.
3. **Junk** counts as nothing. A trade of nothing but junk is declined.
4. **Random skins** are below 150 medals, not wished for and neither Legendary nor Mythic.
   A trade of nothing else is declined. If the trade pays without them, they are a bonus.
   Otherwise there may be only a few, and the rest must cover 90% of what you give.
5. **Profit** must reach `min_profit_percent`, plus 5% per point of demand
   you lose and 2% per item you get beyond the number you give. So one good vehicle is not
   swapped for fifty cheap ones. `use_demand` and `split_penalty_percent` change that. A trade
   that doubles your money passes anyway.
6. **Doubts**, if you turned them on: too much profit, an unrated item, a jump in price.

An extra item is a bonus and does not spoil a trade that already pays, unless you ruled it
out yourself with rule 1, `reject_junk` or `max_profit_percent`.

## How an offer is built

An offer fits the 12 cells of a window side. Copies of an item share a cell, and there are
at most `max_offer_items` items.

The first offer leaves you up to `start_profit_percent` profit. Among the offers worth that
much, the bot prefers, in this order:

1. sections from `give_first`;
2. no skins, if you want a vehicle or a weapon;
3. the lowest price, where 2% counts as equal;
4. spare copies before last ones;
5. several copies of an item rather than all different ones, and few items.

Cheap skins are never used to pay for a vehicle or a weapon. An offer below
`min_offer_percent` of the price is not made at all.

## Prices

- All prices come from wttd.trade. The whole list takes about twenty seconds and is fetched
  in parts of about two seconds, so the bot never freezes for long.
- The bot uses prices up to an hour old and fetches those older than a minute again right
  before ready.
- If the website does not answer, the bot asks you about a trade with an old price, and
  declines one with no price at all. It never accepts on an old price by itself.
- Two different items with one name are never guessed. Use the id, such as `skins-305`.
