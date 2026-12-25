from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Item:
    """
    An item from the website's catalogue.

    Instances are immutable and hashable, so they can be used as dictionary keys,
    for example in :meth:`~wttd.WttdClient.evaluate_trade`.

    **Usage**

    .. code-block:: python

        from wttd import WttdClient

        with WttdClient() as wttd:
            item = wttd.find("Gold Rush")
            print(f"{item.name} ({item.rarity}): {item.raw_value} medals")
    """

    id: str
    """Identifier used by the website, for example ``Vehicles-328``."""
    name: str
    """Display name."""
    description: str
    """Description shown on the website."""
    type: str
    """Lower-case category: ``vehicles``, ``weapons`` or ``skins``."""
    rarity: str
    """Rarity, for example ``Common``, ``Mythic`` or ``Limited``."""
    value: float | None
    """Community price in medals, or ``None`` if the item has no price."""
    raw_value: str
    """Price as the website shows it: ``45``, ``17.3k`` or ``Untradable``."""
    robux_price: int | None
    """Price in Robux, or ``None`` if there is none."""
    demand: float
    """Demand rating from 0 to 10."""
    year: str | None
    """Release year, if the website lists it."""
    limited: bool
    """Whether the item is limited."""
    animated: bool
    """Whether the item is animated."""
    bullet_vfx: bool
    """Whether the item has bullet visual effects."""
