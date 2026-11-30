"""Проверка лаунчеров: именно эти файлы пользователь запускает двойным кликом.

Тест ловит класс ошибок, на котором мы уже спотыкались: Unix-переносы строк,
BOM и не-ASCII текст в .cmd — cmd.exe разбирает такое как мусор и падает
до запуска Python.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAUNCHERS = {
    "start_bot.cmd": ["bot.py", "pause"],
    "stop_bot.cmd": ["taskkill", "pid"],
}
PY_ENTRY = ROOT / "bot.py"


class TestLaunchers(unittest.TestCase):
    def test_files_exist(self) -> None:
        for name in LAUNCHERS:
            self.assertTrue((ROOT / name).is_file(), f"{name} отсутствует")

    def test_no_bom(self) -> None:
        for name in LAUNCHERS:
            raw = (ROOT / name).read_bytes()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), f"{name}: BOM ломает первую команду")

    def test_crlf_line_endings(self) -> None:
        for name in LAUNCHERS:
            raw = (ROOT / name).read_bytes()
            self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"),
                             f"{name}: должны быть только CRLF-переносы")

    def test_ascii_only(self) -> None:
        for name in LAUNCHERS:
            raw = (ROOT / name).read_bytes()
            self.assertEqual([b for b in raw if b > 127], [],
                             f"{name}: кириллица в .cmd ломается в OEM-кодировке")

    def test_expected_content(self) -> None:
        for name, needles in LAUNCHERS.items():
            text = (ROOT / name).read_bytes().decode("ascii").lower()
            for needle in needles:
                self.assertIn(needle, text, f"{name}: нет «{needle}»")

    def test_python_fallback(self) -> None:
        text = (ROOT / "start_bot.cmd").read_bytes().decode("ascii").lower()
        self.assertIn("where python", text)
        self.assertIn("py -3", text)

    def test_entry_point_exists(self) -> None:
        self.assertTrue(PY_ENTRY.is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)
