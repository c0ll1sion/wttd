from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Quote:
    """
    The quote shown on the website's home page.

    **Usage**

    .. code-block:: python

        from wttd import WttdClient

        with WttdClient() as wttd:
            quote = wttd.quote()
            print(quote.text, f"(added by {quote.author})" if quote.author else "")
    """

    text: str
    """Text of the quote."""
    author: str | None
    """Name of the profile attached to the quote, if the website shows one."""
    avatar_url: str | None
    """Avatar of that profile, if any."""
