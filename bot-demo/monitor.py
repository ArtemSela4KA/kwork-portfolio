"""Мониторинг RSS и вычисление новых записей (чистые функции, без сети в тестах)."""
from __future__ import annotations

import hashlib
import re
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone

USER_AGENT = "PortfolioWatcher/1.0 (+telegram notifier demo)"


@dataclass(frozen=True)
class Item:
    uid: str
    title: str
    link: str
    published: str = ""


def _text(node: ET.Element, *tags: str) -> str:
    for tag in tags:
        found = node.find(tag)
        if found is not None and (found.text or "").strip():
            return found.text.strip()
    return ""


def parse_rss(xml_text: str) -> list[Item]:
    """Разбирает RSS/Atom в список Item. Работает и с <item>, и с <entry>."""
    root = ET.fromstring(xml_text)
    items: list[Item] = []
    for node in list(root.iter("item")) + list(root.iter("entry")):
        title = _text(node, "title")
        link = _text(node, "link")
        if not link:
            link_node = node.find("link")
            if link_node is not None:
                link = link_node.get("href", "")
        guid = _text(node, "guid", "id") or link or title
        published = _text(node, "pubDate", "published", "updated")
        uid = hashlib.sha1(guid.encode("utf-8")).hexdigest()[:16]
        items.append(Item(uid=uid, title=title or "(без заголовка)", link=link,
                          published=published))
    return items


def fetch_feed(url: str, timeout: int = 20) -> list[Item]:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return parse_rss(response.read().decode("utf-8", errors="replace"))


def new_items(items: list[Item], seen: set[str], limit: int = 10) -> list[Item]:
    """Отбирает записи, которых не было в seen. Порядок исходный, не больше limit."""
    fresh: list[Item] = []
    for item in items:
        if item.uid in seen:
            continue
        fresh.append(item)
        if len(fresh) >= limit:
            break
    return fresh


def clean(text: str, limit: int = 120) -> str:
    text = re.sub(r"<[^>]+>", "", text or "")
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def format_digest(fresh: list[Item], total: int, source_name: str = "") -> str:
    """Текст уведомления для Telegram."""
    if not fresh:
        return ""
    head = f"🔔 Новое в {source_name or 'источнике'}: {len(fresh)}"
    lines = [head, ""]
    for item in fresh:
        lines.append(f"• {clean(item.title)}")
        if item.link:
            lines.append(f"  {item.link}")
    lines.append("")
    lines.append(f"Всего записей в ленте: {total}")
    return "\n".join(lines)


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
