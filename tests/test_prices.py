"""The price cache."""

import tempfile
import unittest
from pathlib import Path

from wttd import PriceBook

from .fakes import Clock, Site


class Prices(unittest.TestCase):
    def test_cached_saved_and_aged(self):
        site, clock = Site(), Clock()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "prices.json"
            prices = PriceBook(site.client(), path, clock=clock)
            prices.find("Jet", max_age=3600)
            asked = site.requests
            prices.find("jet", max_age=3600)
            self.assertEqual(site.requests, asked, "asked again within max_age")

            clock.advance(100)
            again = PriceBook(site.client(), path, clock=clock)
            item = again.find("Jet", max_age=3600)
            self.assertEqual(site.requests, asked, "the file was not used")

            clock.advance(4000)
            site.down = True
            item = again.find("Jet", max_age=3600)
            self.assertTrue(again.is_stale(item, max_age=3600))

    def test_prices_can_be_loaded_ahead(self):
        site = Site()
        prices = PriceBook(site.client())
        unknown = prices.load(["Jet", "No such thing"], max_age=3600)
        self.assertEqual(unknown, ["No such thing"])
        asked = site.requests
        prices.find("Jet", max_age=3600)
        self.assertEqual(site.requests, asked)


if __name__ == "__main__":
    unittest.main()
