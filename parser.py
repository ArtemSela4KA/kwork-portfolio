#!/usr/bin/env python
"""Универсальный парсер каталогов: несколько источников, пагинация, выгрузка CSV/JSON.

Демонстрационный проект для портфолио: показывает работу с несколькими источниками,
повторными попытками, вежливыми задержками, дедупликацией и выгрузкой в два формата.

Примеры:
    python parser.py --source books --pages 3 --out output/books.csv
    python parser.py --source hn --out output/hn.json --format json
"""
from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from urllib.parse import urljoin

from lxml import html as lxml_html

ROOT = Path(__file__).resolve().parent
USER_AGENT = "PortfolioParser/1.0 (+educational demo; polite crawling)"
LOG = logging.getLogger("parser")


@dataclass
class Item:
    source: str
    title: str
    url: str
    price: str = ""
    rating: str = ""
    extra: dict = field(default_factory=dict)


def fetch(url: str, retries: int = 3, timeout: int = 20, delay: float = 1.0) -> str:
    """Загрузка страницы с повторными попытками и экспоненциальной паузой."""
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                charset = response.headers.get_content_charset() or "utf-8"
                return response.read().decode(charset, errors="replace")
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as exc:
            last_error = exc
            wait = delay * attempt
            LOG.warning("попытка %s/%s для %s не удалась: %s; пауза %.1f с",
                        attempt, retries, url, exc, wait)
            time.sleep(wait)
    raise RuntimeError(f"не удалось загрузить {url}: {last_error}")


def parse_books(page_html: str, base_url: str) -> tuple[list[Item], str | None]:
    """Каталог books.toscrape.com: карточки книг + ссылка на следующую страницу."""
    tree = lxml_html.fromstring(page_html)
    items: list[Item] = []
    for card in tree.xpath('//article[contains(@class, "product_pod")]'):
        links = card.xpath('.//h3/a')
        if not links:
            continue
        link = links[0]
        prices = card.xpath('.//p[contains(@class, "price_color")]/text()')
        ratings = card.xpath('.//p[contains(@class, "star-rating")]/@class')
        title = (link.get("title") or link.text_content()).strip()
        items.append(Item(
            source="books",
            title=title,
            url=urljoin(base_url, link.get("href", "")),
            price=prices[0].strip() if prices else "",
            rating=ratings[0].replace("star-rating", "").strip() if ratings else "",
        ))
    next_links = tree.xpath('//li[contains(@class, "next")]/a/@href')
    next_url = urljoin(base_url, next_links[0]) if next_links else None
    return items, next_url


def parse_hn(page_html: str, base_url: str) -> tuple[list[Item], str | None]:
    """Front page Hacker News: заголовок, ссылка, рейтинг, автор."""
    tree = lxml_html.fromstring(page_html)
    items: list[Item] = []
    for row in tree.xpath('//tr[contains(@class, "athing")]'):
        title_links = row.xpath('.//span[contains(@class, "titleline")]/a')
        if not title_links:
            continue
        link = title_links[0]
        follow = row.getnext()
        score = ""
        author = ""
        if follow is not None:
            scores = follow.xpath('.//span[contains(@class, "score")]/text()')
            authors = follow.xpath('.//a[contains(@class, "hnuser")]/text()')
            score = scores[0].strip() if scores else ""
            author = authors[0].strip() if authors else ""
        items.append(Item(
            source="hn",
            title=link.text_content().strip(),
            url=link.get("href", ""),
            extra={"score": score, "author": author, "rank": row.get("id", "")},
        ))
    more_links = tree.xpath('//a[contains(@class, "morelink")]/@href')
    next_url = urljoin(base_url, more_links[0]) if more_links else None
    return items, next_url


SOURCES = {
    "books": {"start": "https://books.toscrape.com/", "parse": parse_books},
    "hn": {"start": "https://news.ycombinator.com/", "parse": parse_hn},
}


def crawl(source: str, pages: int, delay: float) -> list[Item]:
    config = SOURCES[source]
    url: str | None = config["start"]
    collected: list[Item] = []
    seen: set[str] = set()
    page_number = 1
    while url and page_number <= pages:
        LOG.info("страница %s: %s", page_number, url)
        page_html = fetch(url, delay=delay)
        items, next_url = config["parse"](page_html, url)
        for item in items:
            key = item.url or item.title
            if key in seen:
                continue
            seen.add(key)
            collected.append(item)
        LOG.info("  найдено %s, всего %s", len(items), len(collected))
        url = next_url
        page_number += 1
        if url:
            time.sleep(delay)
    return collected


def write_csv(items: list[Item], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    flat = [{**asdict(item), "extra": json.dumps(item.extra, ensure_ascii=False)} for item in items]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(flat[0].keys()) if flat else ["source"])
        writer.writeheader()
        writer.writerows(flat)


def write_json(items: list[Item], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([asdict(i) for i in items], ensure_ascii=False, indent=1),
                    encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Парсер каталогов (демо для портфолио)")
    parser.add_argument("--source", choices=sorted(SOURCES), default="books")
    parser.add_argument("--pages", type=int, default=1, help="сколько страниц обойти")
    parser.add_argument("--delay", type=float, default=1.0, help="пауза между запросами, сек")
    parser.add_argument("--out", default="output/result.csv")
    parser.add_argument("--format", choices=("csv", "json"), default=None)
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(asctime)s %(levelname)s %(message)s")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    items = crawl(args.source, args.pages, args.delay)
    out_path = Path(args.out)
    fmt = args.format or ("json" if out_path.suffix.lower() == ".json" else "csv")
    if fmt == "json":
        write_json(items, out_path)
    else:
        write_csv(items, out_path)
    print(f"собрано {len(items)} записей -> {out_path}")
    if items:
        print(f"пример: {items[0].title[:70]} | {items[0].price or items[0].extra.get('score', '')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
