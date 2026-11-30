"""Проверки обработки сетевых сбоев: таймаут long polling — не ошибка."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import bot  # noqa: E402


class TestTransient(unittest.TestCase):
    def test_socket_timeout_is_transient(self) -> None:
        self.assertTrue(bot.is_transient("Telegram getUpdates: сеть недоступна "
                                         "(<urlopen error The read operation timed out>)"))

    def test_timeout_word(self) -> None:
        self.assertTrue(bot.is_transient("timeout"))

    def test_auth_error_is_not_transient(self) -> None:
        self.assertFalse(bot.is_transient("Telegram sendMessage: HTTP 401 Unauthorized"))

    def test_chat_not_found_is_not_transient(self) -> None:
        self.assertFalse(bot.is_transient("Telegram sendMessage: chat not found"))

    def test_empty_is_not_transient(self) -> None:
        self.assertFalse(bot.is_transient(""))


class TestClientTimeout(unittest.TestCase):
    def test_updates_wait_longer_than_server(self) -> None:
        """Клиентский таймаут обязан быть больше серверного, иначе рвётся раньше ответа."""
        captured = {}

        class FakeTelegram(bot.Telegram):
            def call(self, method, payload=None, client_timeout=None):  # noqa: D401
                captured["method"] = method
                captured["server_timeout"] = payload.get("timeout")
                captured["client_timeout"] = client_timeout
                return []

        FakeTelegram("dummy").updates(offset=0, timeout=25)
        self.assertEqual(captured["method"], "getUpdates")
        self.assertEqual(captured["server_timeout"], 25)
        self.assertGreater(captured["client_timeout"], captured["server_timeout"])
        self.assertGreaterEqual(captured["client_timeout"], captured["server_timeout"] + 10)


if __name__ == "__main__":
    unittest.main(verbosity=2)
