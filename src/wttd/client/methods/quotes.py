from ...parsers import parse_quote
from ...types import Quote
from ..base import BaseClient


class QuoteMethods(BaseClient):
    """Methods for the home page quote."""

    def quote(self) -> Quote:
        """
        Get the quote shown on the website's home page.

        :return: The quote, with its author if the website shows one.

        **Usage**

        .. code-block:: python

            from wttd import WttdClient

            with WttdClient() as wttd:
                print(wttd.quote().text)
        """
        return self._fetch("/api/quote", {}, parse_quote)
