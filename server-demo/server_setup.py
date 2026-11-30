#!/usr/bin/env python
"""Генератор конфигураций приватного туннеля: Xray VLESS+Reality и WireGuard.

Демонстрация навыка «настройка сервера» без доступа к серверу: конфиги, ключи,
права доступа и проверка состояния — всё локально и проверяемо.

    python server_setup.py --protocol vless --out ./out
    python server_setup.py --protocol wg    --out ./out
    python server_setup.py --protocol vless --out ./out --check
    python server_setup.py --protocol vless --out ./out --force   # перезаписать
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import stat
import sys
import uuid
from pathlib import Path

import x25519

ROOT = Path(__file__).resolve().parent
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

DEFAULT_SNI = "www.microsoft.com"


def _chmod_600(path: Path) -> None:
    """Секреты должны читаться только владельцем. На Windows режим POSIX не работает."""
    if os.name == "posix":
        path.chmod(0o600)


def _write(path: Path, content: str, force: bool) -> str:
    """Идемпотентная запись: существующий файл не перезаписывается без --force."""
    if path.exists() and not force:
        return "skip"
    path.write_text(content, encoding="utf-8")
    _chmod_600(path)
    return "written"


def build_vless(port: int, sni: str) -> tuple[dict, dict]:
    """Конфиг Xray + клиентская часть. Ключи Reality — настоящие X25519."""
    private, public = x25519.keypair()
    short_id = os.urandom(8).hex()
    user_id = str(uuid.uuid4())

    server = {
        "log": {"loglevel": "warning"},
        "inbounds": [{
            "listen": "0.0.0.0",
            "port": port,
            "protocol": "vless",
            "settings": {
                "clients": [{"id": user_id, "flow": "xtls-rprx-vision"}],
                "decryption": "none",
            },
            "streamSettings": {
                "network": "tcp",
                "security": "reality",
                "realitySettings": {
                    "dest": f"{sni}:443",
                    "serverNames": [sni],
                    "privateKey": private,
                    "shortIds": [short_id],
                },
            },
        }],
        "outbounds": [{"protocol": "freedom", "tag": "direct"}],
    }
    client = {
        "protocol": "vless",
        "address": "YOUR_SERVER_IP",
        "port": port,
        "id": user_id,
        "flow": "xtls-rprx-vision",
        "security": "reality",
        "sni": sni,
        "publicKey": public,
        "shortId": short_id,
        "fingerprint": "chrome",
    }
    return server, client


def build_wireguard(port: int, address: str) -> tuple[dict, dict]:
    """Конфиг сервера и клиента WireGuard с настоящими ключами."""
    server_private, server_public = x25519.keypair()
    client_private, client_public = x25519.keypair()
    psk = x25519.preshared_key()

    server_conf = (
        "[Interface]\n"
        f"Address = 10.66.66.1/24\n"
        f"ListenPort = {port}\n"
        f"PrivateKey = {server_private}\n"
        "\n"
        "[Peer]\n"
        "# client-1\n"
        f"PublicKey = {client_public}\n"
        f"PresharedKey = {psk}\n"
        "AllowedIPs = 10.66.66.2/32\n"
    )
    client_conf = (
        "[Interface]\n"
        f"Address = {address}\n"
        "DNS = 1.1.1.1\n"
        f"PrivateKey = {client_private}\n"
        "\n"
        "[Peer]\n"
        f"PublicKey = {server_public}\n"
        f"PresharedKey = {psk}\n"
        "Endpoint = YOUR_SERVER_IP:" + str(port) + "\n"
        "AllowedIPs = 0.0.0.0/0, ::/0\n"
        "PersistentKeepalive = 25\n"
    )
    return (
        {"server_public": server_public, "client_public": client_public, "port": port},
        {"server_conf": server_conf, "client_conf": client_conf},
    )


INSTALL_TEMPLATE = """#!/usr/bin/env bash
# Установка {title} на сервер. Сгенерировано server_setup.py.
# Идемпотентно: повторный запуск не ломает рабочую конфигурацию.
set -euo pipefail

CONFIG_SRC="${{1:-./{config_name}}}"
CONFIG_DIR="{config_dir}"
CONFIG_DST="$CONFIG_DIR/{config_name}"
SERVICE="{service}"

if [[ $EUID -ne 0 ]]; then
  echo "Запуск только от root: sudo bash install.sh" >&2
  exit 1
fi

if [[ ! -f "$CONFIG_SRC" ]]; then
  echo "Не найден конфиг: $CONFIG_SRC" >&2
  exit 2
fi

echo "[1/5] пакеты"
if ! command -v {binary} >/dev/null 2>&1; then
{install_cmd}
else
  echo "  уже установлено: $(command -v {binary})"
fi

echo "[2/5] конфигурация"
install -d -m 700 "$CONFIG_DIR"
if [[ -f "$CONFIG_DST" ]] && cmp -s "$CONFIG_SRC" "$CONFIG_DST"; then
  echo "  конфиг не изменился — пропускаю"
else
  install -m 600 "$CONFIG_SRC" "$CONFIG_DST"
  echo "  конфиг установлен"
fi

echo "[3/5] файрвол"
if command -v ufw >/dev/null 2>&1; then
  ufw allow {port}/tcp >/dev/null 2>&1 || true
  echo "  порт {port}/tcp открыт"
else
  echo "  ufw не найден — проверьте правила вручную"
fi

echo "[4/5] сервис"
systemctl enable "$SERVICE" >/dev/null 2>&1 || true
systemctl restart "$SERVICE"
sleep 2

echo "[5/5] проверка"
if systemctl is-active --quiet "$SERVICE"; then
  echo "  сервис активен: $SERVICE"
else
  echo "  ОШИБКА: сервис не запустился, смотрите journalctl -u $SERVICE" >&2
  exit 3
fi

if ss -ltnp 2>/dev/null | grep -q ":{port} "; then
  echo "  порт {port} слушается"
else
  echo "  ВНИМАНИЕ: порт {port} не слушается" >&2
fi

echo "готово. Проверить состояние: python server_setup.py --protocol {protocol} --check"
"""


def render_install(protocol: str, port: int) -> str:
    """Скрипт установки с LF-переносами (Linux), без CRLF."""
    if protocol == "vless":
        spec = {
            "title": "Xray VLESS+Reality",
            "config_name": "config.json",
            "config_dir": "/usr/local/etc/xray",
            "service": "xray",
            "binary": "xray",
            "install_cmd": ('  bash -c "$(curl -L https://github.com/XTLS/Xray-install/raw/main/'
                            'install-release.sh)" @ install'),
        }
    else:
        spec = {
            "title": "WireGuard",
            "config_name": "wg0.conf",
            "config_dir": "/etc/wireguard",
            "service": "wg-quick@wg0",
            "binary": "wg",
            "install_cmd": "  apt-get update && apt-get install -y wireguard",
        }
    spec.update({"protocol": protocol, "port": port})
    return INSTALL_TEMPLATE.format(**spec)


def validate_shell(script: str) -> list[str]:
    """Структурные проверки скрипта — то, что можно проверить без bash."""
    problems: list[str] = []
    if not script.startswith("#!/usr/bin/env bash"):
        problems.append("нет shebang bash")
    if "set -euo pipefail" not in script:
        problems.append("нет строгого режима set -euo pipefail")
    if "\r\n" in script:
        problems.append("CRLF вместо LF — bash не выполнит такой файл")
    if "EUID" not in script:
        problems.append("нет проверки root")
    if "chmod" not in script and "-m 600" not in script:
        problems.append("нет установки прав на конфиг")
    if script.count('"$') < 3:
        problems.append("переменные не экранированы — риск пробелов в путях")
    return problems


def write_install(out: Path, protocol: str, port: int, force: bool) -> str:
    path = out / "install.sh"
    if path.exists() and not force:
        return "skip"
    path.write_bytes(render_install(protocol, port).encode("utf-8"))
    if os.name == "posix":
        path.chmod(0o755)
    return "written"


def check(out: Path, protocol: str) -> int:
    """Проверка состояния: файлы, права, валидность содержимого."""
    problems: list[str] = []
    expected = ["server.json", "client.json"] if protocol == "vless" else ["wg-server.conf", "wg-client.conf"]
    for name in expected:
        path = out / name
        if not path.is_file():
            problems.append(f"нет файла {name}")
            continue
        if os.name == "posix":
            mode = stat.S_IMODE(path.stat().st_mode)
            if mode & 0o077:
                problems.append(f"{name}: права {oct(mode)} — должны быть 600")
        if path.suffix == ".json":
            try:
                json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                problems.append(f"{name}: битый JSON ({exc})")

    if protocol == "vless" and (out / "server.json").is_file():
        server = json.loads((out / "server.json").read_text(encoding="utf-8"))
        inbound = (server.get("inbounds") or [{}])[0]
        reality = inbound.get("streamSettings", {}).get("realitySettings", {})
        if not reality.get("privateKey"):
            problems.append("server.json: нет приватного ключа Reality")
        if not reality.get("serverNames"):
            problems.append("server.json: не указан маскировочный домен (SNI)")

    if problems:
        print("проверка не пройдена:")
        for item in problems:
            print(f"  - {item}")
        return 1
    print(f"проверка пройдена: {len(expected)} файла, права и содержимое в порядке")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Генератор конфигов приватного туннеля")
    parser.add_argument("--protocol", choices=("vless", "wg"), default="vless")
    parser.add_argument("--out", default="out")
    parser.add_argument("--port", type=int, default=443)
    parser.add_argument("--sni", default=DEFAULT_SNI, help="домен маскировки для Reality")
    parser.add_argument("--address", default="10.66.66.2/32", help="адрес клиента в туннеле")
    parser.add_argument("--check", action="store_true", help="только проверить состояние")
    parser.add_argument("--force", action="store_true", help="перезаписать существующие файлы")
    parser.add_argument("--with-install", action="store_true",
                        help="сгенерировать install.sh для установки на сервер")
    args = parser.parse_args()

    out = Path(args.out)
    if args.check:
        return check(out, args.protocol)

    out.mkdir(parents=True, exist_ok=True)
    results: list[str] = []

    if args.protocol == "vless":
        server, client = build_vless(args.port, args.sni)
        results.append(f"server.json: {_write(out / 'server.json', json.dumps(server, indent=2), args.force)}")
        results.append(f"client.json: {_write(out / 'client.json', json.dumps(client, indent=2), args.force)}")
    else:
        _, files = build_wireguard(args.port, args.address)
        results.append(f"wg-server.conf: {_write(out / 'wg-server.conf', files['server_conf'], args.force)}")
        results.append(f"wg-client.conf: {_write(out / 'wg-client.conf', files['client_conf'], args.force)}")

    for line in results:
        print(line)
    if args.with_install:
        status = write_install(out, args.protocol, args.port, args.force)
        results.append(f"install.sh: {status}")
        if status == "written":
            problems = validate_shell(render_install(args.protocol, args.port))
            print("install.sh: " + ("структура в порядке" if not problems
                                    else "проблемы: " + ", ".join(problems)))
            print(f"  на сервере: scp install.sh root@host:/tmp/ && ssh root@host "
                  f"'bash /tmp/install.sh /tmp/{out.name}/*'")
    changed = sum(1 for line in results if line.endswith("written"))
    print(f"\nготово: изменено файлов {changed}, пропущено {len(results) - changed}")
    if changed == 0:
        print("конфигурация уже существует — повторный запуск ничего не меняет (идемпотентность)")
    print(f"проверить состояние: python server_setup.py --protocol {args.protocol} --out {out} --check")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
