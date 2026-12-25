# Contributing

Thanks for helping to improve wttd.

## Reporting a problem

Open an [issue](https://github.com/c0ll1sion/wttd/issues) with the command or
code you ran, the full error message, and your Python and OS versions.

## Setting up

With [uv](https://docs.astral.sh/uv/):

```bash
git clone https://github.com/c0ll1sion/wttd.git
cd wttd
uv sync
```

Or with `venv` and pip 25.1+:

```bash
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -e . --group dev
```

## Before opening a pull request

All of these must pass; CI runs the same checks. With the pip setup, leave out
`uv run`.

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run python -m unittest
```

Tests must not contact wttd.trade. Then try your change from the command line,
for example `uv run wttd top`.

## Project layout

```text
src/wttd/
├── client/         WttdClient
│   └── methods/    API methods, one file per group
├── types/          data returned by the client
├── enums/          Action, Currency, Reason, TimeRange, Verdict
├── exceptions/     error hierarchy
├── network/        HTTP requests, pacing, retries, cache
├── parsers/        JSON to types
├── utils/          trade calculator, decision rules, offer builder
├── trading/        judge, price cache, trade bot
├── cli/            the wttd command
└── jsonapi.py      trade requests as JSON
tests/              offline tests with a fake website
```

## Documentation style

Every public class and method has a reStructuredText docstring: a summary,
`:param:`, `:return:` and `:raises:` fields, and a `**Usage**` section with a
runnable `.. code-block:: python` example. `ruff format` formats the examples.
Modules do not have their own docstrings.

## Guidelines

- Keep one change per pull request and add a line to [CHANGELOG.md](CHANGELOG.md).
- wttd only reads the website and never touches the game.
