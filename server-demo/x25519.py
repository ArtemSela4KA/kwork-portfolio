"""Curve25519 (X25519) на чистом Python — для генерации ключей WireGuard и Reality.

Реализация по RFC 7748. Зависимостей нет: `cryptography`/`nacl` в окружении
отсутствуют, а обещанные ключи должны быть настоящими, а не заглушками.
"""
from __future__ import annotations

import os
from base64 import b64encode

P = 2 ** 255 - 19
A24 = 121665


def _clamp(k: bytes) -> int:
    value = int.from_bytes(k, "little")
    value &= ~7
    value &= ~(128 << 8 * 31)
    value |= 64 << 8 * 31
    return value


def x25519(private_key: bytes, peer_public: bytes | None = None) -> bytes:
    """Скалярное умножение. При peer_public=None считается базовая точка (9)."""
    if len(private_key) != 32:
        raise ValueError("приватный ключ должен быть 32 байта")
    k = _clamp(private_key)
    u = 9 if peer_public is None else int.from_bytes(peer_public, "little") & ((1 << 255) - 1)

    x1, x2, z2, x3, z3 = u, 1, 0, u, 1
    swap = 0
    for t in reversed(range(255)):
        bit = (k >> t) & 1
        swap ^= bit
        if swap:
            x2, x3 = x3, x2
            z2, z3 = z3, z2
        swap = bit
        a = (x2 + z2) % P
        aa = a * a % P
        b = (x2 - z2) % P
        bb = b * b % P
        e = (aa - bb) % P
        c = (x3 + z3) % P
        d = (x3 - z3) % P
        da = d * a % P
        cb = c * b % P
        x3 = (da + cb) ** 2 % P
        z3 = x1 * (da - cb) ** 2 % P
        x2 = aa * bb % P
        z2 = e * (aa + A24 * e) % P
    if swap:
        x2, x3 = x3, x2
        z2, z3 = z3, z2
    return (x2 * pow(z2, P - 2, P) % P).to_bytes(32, "little")


def generate_private_key() -> bytes:
    return os.urandom(32)


def public_key(private_key: bytes) -> bytes:
    return x25519(private_key)


def b64(raw: bytes) -> str:
    return b64encode(raw).decode("ascii")


def keypair() -> tuple[str, str]:
    """(приватный, публичный) в base64 — формат WireGuard/Reality."""
    private = generate_private_key()
    return b64(private), b64(public_key(private))


def preshared_key() -> str:
    return b64(os.urandom(32))
