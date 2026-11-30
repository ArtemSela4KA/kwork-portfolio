#!/usr/bin/env python
"""Telegram-бот мониторинга: следит за RSS и присылает только новое.

Демонстрационный проект для портфолио. Зависимостей нет — только стандартная
библиотека. Состояние (уже отправленные записи, offset апдейтов) хранится в JSON.

Команды в чате: /start, /check (проверить сейчас), /status, /mute, /unmute.

Запуск:
    python bot.py --once            # один проход: проверить ленту и отправить новое
    python bot.py --loop            # постоянная работа с интервалом из config.json
    python bot.py --dry-run         # показать, что было бы отправлено, без Telegram
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict
from pathlib import Path

import monitor

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "config.json"
STATE_DIR = ROOT / "data"
STATE_PATH = STATE_DIR / "state.json"
PID_FILE = STATE_DIR / "bot.pid"
API = "https://api.telegram.org/bot{token}/{method}"
LOG = logging.getLogger("bot")

if hasattr(sys.stdout, "reconfigure"):  # консоль Windows не умеет эмодзи в cp1251
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)


# ---------------------------------------------------------------- конфигурация

def load_config() -> dict:
    config = {
        "feed_url": "https://news.ycombinator.com/rss",
        "source_name": "Hacker News",
        "interval_sec": 300,
        "max_items_per_message": 10,
        "chat_id": "",
    }
    if CONFIG_PATH.exists():
        config.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
    return config


def save_config(config: dict) -> None:
    CONFIG_PATH.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")


def load_token() -> str:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if token:
        return token
    for path in (ROOT / "secrets" / "token.txt", ROOT / ".env"):
        if path.exists():
            text = path.read_text(encoding="utf-8-sig").strip()
            if path.name == ".env":
                for line in text.splitlines():
                    if line.startswith("TELEGRAM_BOT_TOKEN="):
                        return line.split("=", 1)[1].strip()
                continue
            return text
    raise SystemExit("нет токена: secrets/token.txt, .env или TELEGRAM_BOT_TOKEN")


# -------------------------------------------------------------------- состояние

def load_state() -> dict:
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            LOG.warning("состояние повреждено, начинаю заново")
    return {"seen": [], "offset": 0, "muted": False, "sent": 0}


def save_state(state: dict) -> None:
    STATE_DIR.mkdir(exist_ok=True)
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, STATE_PATH)


# ------------------------------------------------------------------ telegram

class Telegram:
    def __init__(self, token: str, timeout: int = 25) -> None:
        self.token = token
        self.timeout = timeout

    def call(self, method: str, payload: dict | None = None,
             client_timeout: float | None = None) -> dict:
        data = urllib.parse.urlencode(payload or {}).encode()
        request = urllib.request.Request(API.format(token=self.token, method=method), data=data)
        try:
            with urllib.request.urlopen(request,
                                        timeout=client_timeout or self.timeout) as response:
                body = json.loads(response.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            try:
                detail = json.loads(detail).get("description", detail)
            except json.JSONDecodeError:
                pass
            raise RuntimeError(f"Telegram {method}: HTTP {exc.code} {detail}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise RuntimeError(f"Telegram {method}: сеть недоступна ({exc})") from exc
        if not body.get("ok"):
            raise RuntimeError(f"Telegram {method}: {body.get('description')}")
        return body["result"]

    def get_me(self) -> dict:
        return self.call("getMe")

    def send(self, chat_id: str, text: str) -> dict:
        return self.call("sendMessage", {
            "chat_id": chat_id,
            "text": text,
            "disable_web_page_preview": "true",
        })

    def updates(self, offset: int, timeout: int = 25) -> list[dict]:
        """Long polling: сервер держит запрос `timeout` секунд, клиент ждёт дольше.

        Если клиентский таймаут равен серверному, соединение рвётся чуть раньше
        ответа — в консоли появляется «The read operation timed out».
        """
        payload = {"offset": offset, "timeout": timeout,
                   "allowed_updates": json.dumps(["message"])}
        return self.call("getUpdates", payload, client_timeout=timeout + 15)


def is_transient(error: str) -> bool:
    """Таймаут long polling — штатное событие, а не ошибка бота."""
    text = (error or "").lower()
    return "timed out" in text or "timeout" in text


# -------------------------------------------------------------------- логика

def check_feed(config: dict, state: dict, limit: int | None = None) -> tuple[str, dict]:
    """Проверяет ленту, возвращает текст уведомления и обновлённое состояние."""
    items = monitor.fetch_feed(config["feed_url"])
    seen = set(state.get("seen", []))
    fresh = monitor.new_items(items, seen, limit or config["max_items_per_message"])
    if not fresh:
        return "", state
    text = monitor.format_digest(fresh, len(items), config.get("source_name", ""))
    seen.update(item.uid for item in fresh)
    state["seen"] = sorted(seen)[-2000:]
    return text, state


def handle_command(text: str, state: dict, config: dict) -> str:
    command = (text or "").strip().split()[0].lower() if text.strip() else ""
    if command in ("/start", "start"):
        return ("Бот на связи. Слежу за " + config.get("source_name", "лентой") +
                ".\n/check — проверить сейчас, /status — состояние, "
                "/mute — пауза, /unmute — продолжить.")
    if command in ("/status", "status"):
        return (f"Источник: {config.get('source_name')}\n"
                f"Записей в памяти: {len(state.get('seen', []))}\n"
                f"Отправлено уведомлений: {state.get('sent', 0)}\n"
                f"Пауза: {'да' if state.get('muted') else 'нет'}\n"
                f"Интервал: {config.get('interval_sec')} с")
    if command in ("/check", "check"):
        text_out, _ = check_feed(config, dict(state))
        return text_out or "Новых записей нет."
    if command in ("/mute", "mute"):
        state["muted"] = True
        return "Уведомления приостановлены."
    if command in ("/unmute", "unmute"):
        state["muted"] = False
        return "Уведомления снова включены."
    return "Неизвестная команда. Доступно: /check, /status, /mute, /unmute."


def run_once(config: dict, state: dict, tg: Telegram | None, dry: bool) -> dict:
    text, state = check_feed(config, state)
    if not text:
        print("новых записей нет")
        return state
    if dry or tg is None:
        print(text)
        return state
    chat_id = config.get("chat_id") or ""
    if not chat_id:
        print("нет chat_id в config.json — уведомление не отправлено")
        return state
    if state.get("muted"):
        print("уведомления на паузе (muted)")
        return state
    tg.send(chat_id, text)
    state["sent"] = int(state.get("sent", 0)) + 1
    print(f"отправлено уведомление ({len(text)} символов)")
    return state


def poll_commands(config: dict, state: dict, tg: Telegram, timeout: int = 25) -> dict:
    """Один цикл опроса команд. Возвращает обновлённое состояние."""
    offset = int(state.get("offset", 0))
    for update in tg.updates(offset, timeout=timeout):
        offset = max(offset, int(update.get("update_id", 0)) + 1)
        message = update.get("message") or {}
        chat = str((message.get("chat") or {}).get("id") or "")
        if chat and not config.get("chat_id"):
            config["chat_id"] = chat
            save_config(config)
            print(f"chat_id сохранён из сообщения: {chat}")
        answer = handle_command(message.get("text", ""), state, config)
        if chat:
            tg.send(chat, answer)
    state["offset"] = offset
    return state


def pid_alive(pid: int) -> bool:
    """Проверка живости процесса. os.kill(pid, 0) на Windows убивает процесс."""
    if pid <= 0:
        return False
    if os.name == "posix":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    try:
        import ctypes

        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        ctypes.windll.kernel32.CloseHandle(handle)
        return True
    except Exception:  # noqa: BLE001
        return False


def other_instance() -> int:
    """PID уже запущенного экземпляра, иначе 0."""
    if not PID_FILE.exists():
        return 0
    try:
        pid = int(PID_FILE.read_text(encoding="utf-8").strip())
    except (TypeError, ValueError):
        return 0
    return pid if pid != os.getpid() and pid_alive(pid) else 0


def run_loop(config: dict, state: dict, tg: Telegram) -> int:
    """Команды отвечают сразу (long polling), лента проверяется по интервалу."""
    other = other_instance()
    if other:
        print(f"Бот уже запущен (pid={other}). Закройте то окно, иначе Telegram "
              f"будет отдавать обновления случайному экземпляру (409 Conflict).")
        return 1
    STATE_DIR.mkdir(exist_ok=True)
    PID_FILE.write_text(str(os.getpid()), encoding="utf-8")

    interval = int(config.get("interval_sec", 300))
    print(f"цикл каждые {interval} с, источник: {config['feed_url']}")
    print("команды в чате: /check, /status, /mute, /unmute")
    last_check = 0.0
    try:
        while True:
            if time.time() - last_check >= interval:
                try:
                    state = run_once(config, state, tg, dry=False)
                    save_state(state)
                except Exception as exc:  # noqa: BLE001
                    print(f"проверка ленты не удалась: {exc}")
                    time.sleep(5)
                last_check = time.time()
            try:
                state = poll_commands(config, state, tg, timeout=10)
                save_state(state)
            except KeyboardInterrupt:
                raise
            except RuntimeError as exc:
                if is_transient(str(exc)):
                    continue  # пауза между long polling — это норма
                if "409" in str(exc):
                    print("Другой экземпляр бота уже забирает обновления (409). "
                          "Закройте второе окно — этот запуск остановлен.")
                    return 1
                print("ошибка опроса:", exc)
                time.sleep(5)
    except KeyboardInterrupt:
        print("\nостановлено пользователем (Ctrl+C). Окно сейчас закроется.")
        save_state(state)
        return 0
    finally:
        if PID_FILE.exists():
            try:
                if PID_FILE.read_text(encoding="utf-8").strip() == str(os.getpid()):
                    PID_FILE.unlink()
            except OSError:
                pass


def main() -> int:
    parser = argparse.ArgumentParser(description="Telegram-бот мониторинга RSS (демо)")
    parser.add_argument("--once", action="store_true", help="один проход")
    parser.add_argument("--loop", action="store_true", help="постоянная работа (по умолчанию)")
    parser.add_argument("--dry-run", action="store_true", help="не отправлять в Telegram")
    parser.add_argument("--pause", action="store_true", help="ждать Enter перед закрытием окна")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(asctime)s %(levelname)s %(message)s")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    # Без флагов — работаем как бот (двойной клик по файлу должен запускать бота,
    # а не делать один проход и закрывать окно).
    if not args.once and not args.loop and not args.dry_run:
        args.loop = True

    config = load_config()
    state = load_state()
    try:
        tg = None if args.dry_run else Telegram(load_token())
        if tg is not None:
            me = tg.get_me()
            print(f'бот: @{me.get("username")} (id {me.get("id")})')
            print(f'источник: {config.get("source_name")} — {config.get("feed_url")}')
            if not config.get("chat_id"):
                print("chat_id ещё не известен: напишите боту /start — он запомнит чат")

        if args.loop:
            if tg is None:
                raise SystemExit("--loop требует токен (без --dry-run)")
            return run_loop(config, state, tg)

        state = run_once(config, state, tg, dry=args.dry_run)
        save_state(state)
        return 0
    except RuntimeError as exc:
        print(f"\nОшибка: {exc}")
        print("Проверьте secrets/token.txt и что бот запущен через @BotFather.")
        return 2
    finally:
        if args.pause:
            try:
                input("\nГотово. Нажмите Enter, чтобы закрыть окно…")
            except EOFError:
                pass


if __name__ == "__main__":
    raise SystemExit(main())
