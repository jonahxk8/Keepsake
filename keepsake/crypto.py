"""Encryption at rest for sealed content (letters + sealed duas).

Authenticated encryption via Fernet (AES-128-CBC + HMAC-SHA256)
from the pinned ``cryptography`` dependency — Python's stdlib has
no sound AEAD, and hand-rolling one would be worse than a
maintained library. Key comes from KEEPSAKE_ENCRYPTION_KEY only,
is never logged, and there is no recovery: lose the key, lose the
sealed letters. Encrypted values are tagged ``enc:v1:`` so plain
and encrypted records can coexist during migration.
"""

from __future__ import annotations

PREFIX = "enc:v1:"


class SealedDecryptError(Exception):
    """Encrypted sealed text could not be decrypted (wrong key or
    tampering). Callers must fail loudly for sealed features and
    never overwrite the ciphertext."""


def is_encrypted(value) -> bool:
    return isinstance(value, str) and value.startswith(PREFIX)


class SealedCrypto:
    """status: disabled (no key) | ok | invalid_key | unavailable."""

    def __init__(self, key: str | None):
        self._fernet = None
        self.status = "disabled"
        self.detail = "KEEPSAKE_ENCRYPTION_KEY not set"
        if not key:
            return
        try:
            from cryptography.fernet import Fernet
        except ImportError:
            self.status = "unavailable"
            self.detail = "cryptography package is not installed"
            return
        try:
            self._fernet = Fernet(key.strip().encode("utf-8"))
        except (ValueError, TypeError):
            self.status = "invalid_key"
            self.detail = ("KEEPSAKE_ENCRYPTION_KEY is not a valid Fernet key "
                           "(generate one as the README describes)")
            return
        self.status = "ok"
        self.detail = "sealed content encrypted at rest (Fernet)"

    @property
    def enabled(self) -> bool:
        return self.status == "ok" and self._fernet is not None

    def encrypt_text(self, plain: str) -> str:
        if not self.enabled:
            raise SealedDecryptError(f"encryption not available: {self.detail}")
        if is_encrypted(plain):
            return plain
        token = self._fernet.encrypt((plain or "").encode("utf-8"))
        return PREFIX + token.decode("ascii")

    def decrypt_text(self, value: str) -> str:
        if not is_encrypted(value):
            return value or ""
        if not self.enabled:
            raise SealedDecryptError(
                "sealed content is encrypted but no usable "
                "KEEPSAKE_ENCRYPTION_KEY is configured")
        from cryptography.fernet import InvalidToken
        try:
            return self._fernet.decrypt(
                value[len(PREFIX):].encode("ascii")).decode("utf-8")
        except (InvalidToken, ValueError, UnicodeDecodeError) as exc:
            raise SealedDecryptError(
                "sealed content could not be decrypted — wrong "
                "KEEPSAKE_ENCRYPTION_KEY or tampered data") from exc

    def verify(self, value: str) -> bool:
        """True when value is plaintext or decrypts under this key."""
        try:
            self.decrypt_text(value)
            return True
        except SealedDecryptError:
            return False


# Stores whose text fields are sealed content, and where they live.
SEALED_FIELDS = {
    "letters": ("letters", "text"),
    "duas": ("duas", "text"),
}


def transform_sealed(name: str, data: dict, crypto: SealedCrypto,
                     mode: str) -> tuple[dict, int]:
    """Deep-copy `data` with sealed text fields encrypted/decrypted.

    Returns (new_data, changed_count). Decrypt failures raise
    SealedDecryptError so callers can refuse to overwrite anything.
    """
    import copy
    if name not in SEALED_FIELDS or not isinstance(data, dict):
        return data, 0
    list_key, field = SEALED_FIELDS[name]
    items = data.get(list_key)
    if not isinstance(items, list):
        return data, 0
    out = copy.deepcopy(data)
    changed = 0
    for item in out[list_key]:
        if not isinstance(item, dict):
            continue
        value = item.get(field)
        if not isinstance(value, str) or not value:
            continue
        if mode == "encrypt" and crypto.enabled and not is_encrypted(value):
            item[field] = crypto.encrypt_text(value)
            changed += 1
        elif mode == "decrypt" and is_encrypted(value):
            item[field] = crypto.decrypt_text(value)  # may raise
            changed += 1
    return out, changed


def count_sealed(name: str, data: dict) -> tuple[int, int]:
    """(encrypted, plaintext) sealed text counts in a store dict."""
    if name not in SEALED_FIELDS or not isinstance(data, dict):
        return 0, 0
    list_key, field = SEALED_FIELDS[name]
    encrypted = plain = 0
    for item in data.get(list_key) or []:
        if isinstance(item, dict) and isinstance(item.get(field), str) and item[field]:
            if is_encrypted(item[field]):
                encrypted += 1
            else:
                plain += 1
    return encrypted, plain
