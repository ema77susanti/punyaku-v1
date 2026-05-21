"""Symmetric encryption helpers used for stream keys and config secrets.

Uses Fernet (AES-128-CBC + HMAC) with a per-installation master key stored
under ``.secrets/master.key``. The master key is created on first use with
mode 0600 on POSIX systems.
"""
from __future__ import annotations

import base64
import os
import threading
from typing import Final

from cryptography.fernet import Fernet, InvalidToken

from app.config.paths import key_file

_LOCK = threading.Lock()
_FERNET: Fernet | None = None
_PREFIX: Final[str] = "enc::"


def _load_or_create_key() -> bytes:
    path = key_file()
    if path.exists():
        return path.read_bytes()
    key = Fernet.generate_key()
    path.write_bytes(key)
    if os.name == "posix":
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    return key


def _fernet() -> Fernet:
    global _FERNET
    if _FERNET is None:
        with _LOCK:
            if _FERNET is None:
                _FERNET = Fernet(_load_or_create_key())
    return _FERNET


def encrypt(value: str) -> str:
    """Encrypt a plaintext string. Empty strings pass through unchanged."""
    if not value:
        return ""
    token = _fernet().encrypt(value.encode("utf-8"))
    return _PREFIX + token.decode("ascii")


def decrypt(value: str) -> str:
    """Decrypt a string produced by :func:`encrypt`. If the value lacks the
    encryption prefix it is returned unchanged (back-compat with plaintext)."""
    if not value:
        return ""
    if not value.startswith(_PREFIX):
        return value
    try:
        return _fernet().decrypt(value[len(_PREFIX):].encode("ascii")).decode("utf-8")
    except InvalidToken:
        return ""


def is_encrypted(value: str) -> bool:
    return bool(value) and value.startswith(_PREFIX)


def mask(value: str, visible: int = 4) -> str:
    """Return a masked representation of a secret (for UI display)."""
    plain = decrypt(value) if is_encrypted(value) else value
    if not plain:
        return ""
    if len(plain) <= visible:
        return "*" * len(plain)
    return plain[:visible] + "*" * (len(plain) - visible)


def stable_device_id() -> str:
    """Return a stable, non-PII identifier for license device binding."""
    import hashlib
    import platform
    import uuid

    parts = [
        platform.node(),
        platform.machine(),
        platform.system(),
        str(uuid.getnode()),  # MAC-derived
    ]
    digest = hashlib.sha256("::".join(parts).encode("utf-8")).hexdigest()
    return base64.urlsafe_b64encode(bytes.fromhex(digest))[:32].decode("ascii")
