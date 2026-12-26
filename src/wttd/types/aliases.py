from collections.abc import Mapping

from .item import Item

ItemRef = Item | str
"""An :class:`~wttd.Item`, or the exact name of one (case-insensitive)."""

Offer = Mapping[str, int] | Mapping[Item, int] | Mapping[ItemRef, int]
"""One side of a trade, as ``{item: quantity}``."""
