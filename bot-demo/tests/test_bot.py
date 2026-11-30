"""Тесты мониторинга и бота: без сети, на фикстурах."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import bot  # noqa: E402
import monitor  # noqa: E402

RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
  <title>Demo feed</title>
  <item>
    <title>First story</title>
    <link>https://example.com/1</link>
    <guid>https://example.com/1</guid>
    <pubDate>Mon, 30 Nov 2026 10:00:00 GMT</pubDate>
  </item>
  <item>
    <title>Second &amp; story</title>
    <link>https://example.com/2</link>
    <guid>https://example.com/2</guid>
  </item>
</channel></rss>
"""


class TestMonitor(unittest.TestCase):
    def setUp(self) -> None:
        self.items = monitor.parse_rss(RSS)

    def test_parse_count(self) -> None:
        self.assertEqual(len(self.items), 2)

    def test_parse_fields(self) -> None:
        first = self.items[0]
        self.assertEqual(first.title, "First story")
        self.assertEqual(first.link, "https://example.com/1")
        self.assertTrue(first.uid)

    def test_entities(self) -> None:
        self.assertEqual(self.items[1].title, "Second & story")

    def test_new_items_filters_seen(self) -> None:
        seen = {self.items[0].uid}
        fresh = monitor.new_items(self.items, seen)
        self.assertEqual([i.title for i in fresh], ["Second & story"])

    def test_new_items_limit(self) -> None:
        fresh = monitor.new_items(self.items, set(), limit=1)
        self.assertEqual(len(fresh), 1)

    def test_digest_empty(self) -> None:
        self.assertEqual(monitor.format_digest([], 5), "")

    def test_digest_content(self) -> None:
        text = monitor.format_digest(self.items, 2, "Demo feed")
        self.assertIn("Demo feed", text)
        self.assertIn("First story", text)
        self.assertIn("Всего записей в ленте: 2", text)

    def test_clean_truncates(self) -> None:
        self.assertTrue(monitor.clean("<b>жирный</b> текст", limit=5).endswith("…"))


class TestBotLogic(unittest.TestCase):
    def setUp(self) -> None:
        self.config = {
            "feed_url": "https://example.com/rss",
            "source_name": "Demo",
            "interval_sec": 60,
            "max_items_per_message": 10,
            "chat_id": "123",
        }
        self.state = {"seen": [], "offset": 0, "muted": False, "sent": 0}

    def test_start_command(self) -> None:
        answer = bot.handle_command("/start", self.state, self.config)
        self.assertIn("Бот на связи", answer)

    def test_status_command(self) -> None:
        answer = bot.handle_command("/status", self.state, self.config)
        self.assertIn("Источник: Demo", answer)
        self.assertIn("Пауза: нет", answer)

    def test_mute_toggle(self) -> None:
        bot.handle_command("/mute", self.state, self.config)
        self.assertTrue(self.state["muted"])
        bot.handle_command("/unmute", self.state, self.config)
        self.assertFalse(self.state["muted"])

    def test_unknown_command(self) -> None:
        answer = bot.handle_command("/чтоэто", self.state, self.config)
        self.assertIn("Неизвестная команда", answer)

    def test_check_feed_detects_new(self) -> None:
        with mock.patch.object(monitor, "fetch_feed", return_value=monitor.parse_rss(RSS)):
            text, state = bot.check_feed(self.config, self.state)
        self.assertIn("First story", text)
        self.assertEqual(len(state["seen"]), 2)

    def test_check_feed_no_repeat(self) -> None:
        with mock.patch.object(monitor, "fetch_feed", return_value=monitor.parse_rss(RSS)):
            _, state = bot.check_feed(self.config, self.state)
            text, _ = bot.check_feed(self.config, state)
        self.assertEqual(text, "")

    def test_state_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            with mock.patch.object(bot, "STATE_PATH", path), mock.patch.object(bot, "STATE_DIR", Path(tmp)):
                bot.save_state(self.state)
                loaded = bot.load_state()
        self.assertEqual(loaded["seen"], [])

    def test_run_once_without_chat(self) -> None:
        config = dict(self.config, chat_id="")
        with mock.patch.object(monitor, "fetch_feed", return_value=monitor.parse_rss(RSS)):
            state = bot.run_once(config, self.state, tg=None, dry=True)
        self.assertEqual(len(state["seen"]), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
