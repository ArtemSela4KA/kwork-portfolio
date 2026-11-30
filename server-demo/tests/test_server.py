"""Тесты генератора конфигов, X25519 и install.sh (без сервера и без сети)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import server_setup  # noqa: E402
import x25519  # noqa: E402

# Тестовый вектор RFC 7748, раздел 5.2
ALICE_PRIVATE = bytes.fromhex(
    "77076d0a7318a57d3c16c17251b26645df4c2f87ebc0992ab177fba51db92c2a")
ALICE_PUBLIC = bytes.fromhex(
    "8520f0098930a754748b7ddcb43ef75a0dbf3a0d26381af4eba4a98eaa9b4e6a")


def run_cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "server_setup.py", *args],
        cwd=Path(__file__).resolve().parent.parent,
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )


class TestX25519(unittest.TestCase):
    def test_rfc7748_vector(self) -> None:
        self.assertEqual(x25519.public_key(ALICE_PRIVATE), ALICE_PUBLIC)

    def test_key_length(self) -> None:
        self.assertEqual(len(x25519.generate_private_key()), 32)

    def test_keypair_format(self) -> None:
        private, public = x25519.keypair()
        self.assertEqual(len(private), 44)  # base64 от 32 байт
        self.assertTrue(private.endswith("="))
        self.assertNotEqual(private, public)

    def test_bad_key_length(self) -> None:
        with self.assertRaises(ValueError):
            x25519.public_key(b"short")


class TestVless(unittest.TestCase):
    def test_structure(self) -> None:
        server, client = server_setup.build_vless(443, "www.microsoft.com")
        inbound = server["inbounds"][0]
        self.assertEqual(inbound["port"], 443)
        self.assertEqual(inbound["protocol"], "vless")
        reality = inbound["streamSettings"]["realitySettings"]
        self.assertTrue(reality["privateKey"])
        self.assertEqual(reality["serverNames"], ["www.microsoft.com"])
        self.assertEqual(client["flow"], "xtls-rprx-vision")
        self.assertEqual(len(client["publicKey"]), 44)
        self.assertEqual(len(client["id"]), 36)  # UUID
        self.assertNotEqual(client["publicKey"], reality["privateKey"])

    def test_keys_are_pair(self) -> None:
        """Публичный ключ, отданный клиенту, должен быть парой к приватному."""
        import base64

        server, client = server_setup.build_vless(443, "example.com")
        private_b64 = server["inbounds"][0]["streamSettings"]["realitySettings"]["privateKey"]
        self.assertEqual(x25519.b64(x25519.public_key(base64.b64decode(private_b64))),
                         client["publicKey"])

    def test_idempotent_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            first = server_setup._write(out / "x.json", "{}", force=False)
            second = server_setup._write(out / "x.json", "{}", force=False)
            forced = server_setup._write(out / "x.json", "{}", force=True)
        self.assertEqual((first, second, forced), ("written", "skip", "written"))

    def test_json_is_valid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.assertEqual(run_cli("--protocol", "vless", "--out", str(out)).returncode, 0)
            json.loads((out / "server.json").read_text(encoding="utf-8"))
            json.loads((out / "client.json").read_text(encoding="utf-8"))

    def test_check_passes_on_generated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.assertEqual(run_cli("--protocol", "vless", "--out", str(out)).returncode, 0)
            check = run_cli("--protocol", "vless", "--out", str(out), "--check")
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)

    def test_check_fails_without_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            check = run_cli("--protocol", "vless", "--out", tmp, "--check")
        self.assertEqual(check.returncode, 1)
        self.assertIn("server.json", check.stdout)

    def test_permissions_600(self) -> None:
        if os.name != "posix":
            self.skipTest("права POSIX проверяются только на Linux")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            server_setup._write(out / "secret.json", "{}", force=False)
            self.assertEqual((out / "secret.json").stat().st_mode & 0o777, 0o600)


class TestWireGuard(unittest.TestCase):
    def test_configs(self) -> None:
        meta, files = server_setup.build_wireguard(51820, "10.66.66.2/32")
        self.assertIn("[Interface]", files["server_conf"])
        self.assertIn("ListenPort = 51820", files["server_conf"])
        self.assertIn("PresharedKey", files["client_conf"])
        self.assertIn("AllowedIPs = 0.0.0.0/0", files["client_conf"])
        self.assertNotIn(meta["server_public"], files["server_conf"])

    def test_check_wg(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.assertEqual(run_cli("--protocol", "wg", "--out", str(out)).returncode, 0)
            check = run_cli("--protocol", "wg", "--out", str(out), "--check")
        self.assertEqual(check.returncode, 0, check.stdout)


class TestInstallScript(unittest.TestCase):
    def test_shell_structure(self) -> None:
        for protocol in ("vless", "wg"):
            script = server_setup.render_install(protocol, 443)
            self.assertEqual(server_setup.validate_shell(script), [], protocol)

    def test_lf_not_crlf(self) -> None:
        script = server_setup.render_install("vless", 443)
        self.assertNotIn("\r\n", script, "bash не выполнит файл с CRLF")

    def test_written_with_on_disk_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            status = server_setup.write_install(out, "vless", 443, force=False)
            raw = (out / "install.sh").read_bytes()
        self.assertEqual(status, "written")
        self.assertNotIn(b"\r\n", raw)
        self.assertTrue(raw.startswith(b"#!/usr/bin/env bash"))

    def test_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            first = server_setup.write_install(out, "wg", 51820, force=False)
            second = server_setup.write_install(out, "wg", 51820, force=False)
        self.assertEqual((first, second), ("written", "skip"))

    def test_cli_with_install(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            result = run_cli("--protocol", "vless", "--out", str(out), "--with-install")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue((out / "install.sh").is_file())

    def test_detects_broken_script(self) -> None:
        problems = server_setup.validate_shell("#!/bin/sh\r\necho hi\n")
        self.assertTrue(any("shebang" in p for p in problems))
        self.assertTrue(any("строгого режима" in p for p in problems))
        self.assertTrue(any("CRLF" in p for p in problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
