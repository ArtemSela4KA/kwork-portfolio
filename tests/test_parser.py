"""Тесты парсера на локальных HTML-фикстурах (без сети)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from parser import Item, parse_books, parse_hn  # noqa: E402


BOOKS_HTML = """
<html><body>
<article class="product_pod">
  <h3><a href="catalogue/a-light-in-the-attic_1000/index.html"
         title="A Light in the Attic">A Light in the ...</a></h3>
  <p class="star-rating Three"></p>
  <p class="price_color">£51.77</p>
  <p class="instock availability">In stock</p>
</article>
<article class="product_pod">
  <h3><a href="catalogue/tipping-the-velvet_999/index.html"
         title="Tipping the Velvet">Tipping the ...</a></h3>
  <p class="star-rating One"></p>
  <p class="price_color">£53.74</p>
</article>
<li class="next"><a href="page-2.html">next</a></li>
</body></html>
"""

HN_HTML = """
<html><body><table>
<tr class="athing" id="111"><td><span class="titleline">
  <a href="https://example.com/one">Show HN: Parser demo</a></span></td></tr>
<tr><td><span class="score">128 points</span><a class="hnuser">alice</a></td></tr>
<tr class="athing" id="222"><td><span class="titleline">
  <a href="https://example.com/two">Another story</a></span></td></tr>
<tr><td><span class="score">42 points</span><a class="hnuser">bob</a></td></tr>
</table></body></html>
"""


class TestBooks(unittest.TestCase):
    def setUp(self) -> None:
        self.items, self.next_url = parse_books(BOOKS_HTML, "https://books.toscrape.com/")

    def test_count(self) -> None:
        self.assertEqual(len(self.items), 2)

    def test_fields(self) -> None:
        first = self.items[0]
        self.assertEqual(first.title, "A Light in the Attic")
        self.assertEqual(first.price, "£51.77")
        self.assertEqual(first.rating, "Three")
        self.assertEqual(first.source, "books")

    def test_absolute_url(self) -> None:
        self.assertTrue(self.items[0].url.startswith("https://books.toscrape.com/catalogue/"))

    def test_pagination(self) -> None:
        self.assertEqual(self.next_url, "https://books.toscrape.com/page-2.html")

    def test_empty_page(self) -> None:
        items, next_url = parse_books("<html><body></body></html>", "https://example.com/")
        self.assertEqual(items, [])
        self.assertIsNone(next_url)


class TestHackerNews(unittest.TestCase):
    def setUp(self) -> None:
        self.items, self.next_url = parse_hn(HN_HTML, "https://news.ycombinator.com/")

    def test_count(self) -> None:
        self.assertEqual(len(self.items), 2)

    def test_title_and_link(self) -> None:
        self.assertEqual(self.items[0].title, "Show HN: Parser demo")
        self.assertEqual(self.items[0].url, "https://example.com/one")

    def test_extra_fields(self) -> None:
        self.assertEqual(self.items[0].extra["score"], "128 points")
        self.assertEqual(self.items[0].extra["author"], "alice")
        self.assertEqual(self.items[0].extra["rank"], "111")


class TestItem(unittest.TestCase):
    def test_defaults(self) -> None:
        item = Item(source="test", title="x", url="https://example.com")
        self.assertEqual(item.price, "")
        self.assertEqual(item.extra, {})


if __name__ == "__main__":
    unittest.main(verbosity=2)
