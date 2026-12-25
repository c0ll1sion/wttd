import re

_AMOUNT = re.compile(r"(\d+(?:\.\d+)?)([km]?)")
_MULTIPLIERS = {"": 1, "k": 1_000, "m": 1_000_000}


def parse_value(raw: str) -> float | None:
    """
    Read a price such as ``45``, ``17.3k`` or the range ``1-2k`` (averaged).

    Unlike the website, which counts anything it cannot read as 0, this returns
    ``None`` so that an unknown price is never mistaken for a worthless item.
    """
    parts = raw.lower().split("-")
    matches = [match for part in parts if (match := _AMOUNT.fullmatch(part.strip()))]
    if len(parts) > 2 or len(matches) != len(parts):
        return None
    shared_suffix = matches[-1][2]
    amounts = [
        float(match[1]) * _MULTIPLIERS[match[2] or shared_suffix] for match in matches
    ]
    return sum(amounts) / len(amounts)
