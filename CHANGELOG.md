# Changelog

## Unreleased

- `TradeBot`: auto-trading with a wishlist, offers, refusals, retargeting, loss
  limits, review, test mode and a trade log. It never touches the game.
- `PriceBook`: cached prices with their age, kept in a file if wanted.
- Trade decisions under your own rules: `WttdClient.decide_trade`, `TradeRules`
  and `Decision`, with rules against junk and padding with skins.
- `WttdClient.suggest_offer`: what to offer from your inventory.
- JSON interface: `JsonApi` and the `wttd auto` command.
- Tests.
- Removed the home page quote: `quote()` and `wttd quote`.
- Trade results are rounded as on the website: the profit is taken from the
  exact totals. `appraise` now returns the unrounded total.
- Added medals are capped at 1 000 000 000, as on the website.

## 0.1.0 (2026-12-25)

First release.

- `WttdClient`: search, exact lookup, top items, items of similar value, price
  history, recent updates, update watcher, quote, trade evaluation.
- `wttd` command line interface with table and JSON output.
- Request pacing, retries, caching that follows the site's `Cache-Control`.
- Typed (`py.typed`), Python 3.11+.
