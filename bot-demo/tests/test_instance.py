"""Защита от второго экземпляра: Telegram отдаёт апдейты только одному."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import bot  # noqa: E402


class TestSingleInstance(unittest.TestCase):
    def test_current_pid_is_alive(self) -> None:
        self.assertTrue(bot.pid_alive(os.getpid()))

    def test_dead_pid(self) -> None:
        self.assertFalse(bot.pid_alive(0))
        self.assertFalse(bot.pid_alive(-5))
        self.assertFalse(bot.pid_alive(999999))

    def test_other_instance_reads_pid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pid_file = Path(tmp) / "bot.pid"
            pid_file.write_text("424242", encoding="utf-8")
            with mock.patch.object(bot, "PID_FILE", pid_file), \
                    mock.patch.object(bot, "pid_alive", return_value=False):
                self.assertEqual(bot.other_instance(), 0, "мёртвый pid не должен блокировать запуск")

    def test_live_other_pid_blocks_start(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pid_file = Path(tmp) / "bot.pid"
            pid_file.write_text("424242", encoding="utf-8")
            with mock.patch.object(bot, "PID_FILE", pid_file), \
                    mock.patch.object(bot, "pid_alive", return_value=True):
                self.assertEqual(bot.other_instance(), 424242)

    def test_own_pid_is_not_other_instance(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pid_file = Path(tmp) / "bot.pid"
            pid_file.write_text(str(os.getpid()), encoding="utf-8")
            with mock.patch.object(bot, "PID_FILE", pid_file):
                self.assertEqual(bot.other_instance(), 0)

    def test_broken_pid_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pid_file = Path(tmp) / "bot.pid"
            pid_file.write_text("не число", encoding="utf-8")
            with mock.patch.object(bot, "PID_FILE", pid_file):
                self.assertEqual(bot.other_instance(), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
