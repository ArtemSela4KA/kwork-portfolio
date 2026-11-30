"""Проверка лаунчера: именно этот файл пользователь запускает двойным кликом.

Тест ловит класс ошибок, на котором мы уже спотыкались: Unix-переносы строк,
BOM и не-ASCII текст в .cmd — cmd.exe разбирает такое как мусор и падает
до запуска Python.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAUNCHER = ROOT / "start_bot.cmd"
PY_ENTRY = ROOT / "bot.py"


class TestLauncher(unittest.TestCase):
    def setUp(self) -> None:
        self.raw = LAUNCHER.read_bytes()

    def test_exists(self) -> None:
        self.assertTrue(LAUNCHER.is_file(), "start_bot.cmd отсутствует")

    def test_no_bom(self) -> None:
        self.assertFalse(self.raw.startswith(b"\xef\xbb\xbf"),
                         "BOM в начале .cmd ломает первую команду")

    def test_crlf_line_endings(self) -> None:
        lf = self.raw.count(b"\n")
        crlf = self.raw.count(b"\r\n")
        self.assertEqual(lf, crlf, "в .cmd должны быть только CRLF-переносы")

    def test_ascii_only(self) -> None:
        bad = [b for b in self.raw if b > 127]
        self.assertEqual(bad, [], "в .cmd должен быть только ASCII: кириллица "
                                  "разбирается cmd.exe в OEM-кодировке как мусор")

    def test_runs_bot(self) -> None:
        text = self.raw.decode("ascii").lower()
        self.assertIn("bot.py", text)
        self.assertIn("pause", text, "без pause окно закрывается при ошибке")

    def test_python_fallback(self) -> None:
        text = self.raw.decode("ascii").lower()
        self.assertIn("where python", text)
        self.assertIn("py -3", text, "нужен запасной запуск через py -3")

    def test_entry_point_exists(self) -> None:
        self.assertTrue(PY_ENTRY.is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)
