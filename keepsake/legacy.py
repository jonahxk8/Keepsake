"""One-time legacy recovery for sealed bodies written by v10.2.

v10.2 briefly offered optional encryption of sealed letters/duas.
The owner removed that feature in v10.2.1: sealed content is
access-controlled storage again, with no key to configure. This
module exists only so that if any ``enc:v1:`` ciphertext was ever
written, it can be decrypted back to plaintext on boot when the
old key is still present in the environment — and preserved
untouched (never overwritten) when it is not.

Decrypt-only, stdlib-only: Fernet tokens are AES-128-CBC with an
HMAC-SHA256 over the whole token. The HMAC is verified (constant
time) before any decryption, so tampered or wrong-key data is
rejected, never partially read. Nothing here can encrypt.
"""

from __future__ import annotations

import base64
import binascii
import copy
import hashlib
import hmac

PREFIX = "enc:v1:"

SEALED_FIELDS = {
    "letters": ("letters", "text"),
    "duas": ("duas", "text"),
}


class LegacyDecryptError(Exception):
    """Legacy ciphertext could not be decrypted. Callers must
    preserve the stored value untouched."""


def is_legacy_encrypted(value) -> bool:
    return isinstance(value, str) and value.startswith(PREFIX)


# --------------------------------------------------------------- AES-128
# Decrypt path only. S-boxes are generated from the GF(2^8)
# definition rather than pasted as tables.

def _gf_mul(a: int, b: int) -> int:
    result = 0
    while b:
        if b & 1:
            result ^= a
        a = ((a << 1) ^ 0x1B) & 0xFF if a & 0x80 else a << 1
        b >>= 1
    return result


def _gf_pow(a: int, power: int) -> int:
    result = 1
    while power:
        if power & 1:
            result = _gf_mul(result, a)
        a = _gf_mul(a, a)
        power >>= 1
    return result


def _build_sboxes() -> tuple[list[int], list[int]]:
    sbox = []
    for value in range(256):
        inv = 0 if value == 0 else _gf_pow(value, 254)
        s = inv
        for shift in (1, 2, 3, 4):
            s ^= ((inv << shift) | (inv >> (8 - shift))) & 0xFF
        sbox.append((s ^ 0x63) & 0xFF)
    inv_sbox = [0] * 256
    for i, s in enumerate(sbox):
        inv_sbox[s] = i
    return sbox, inv_sbox


_SBOX, _INV_SBOX = _build_sboxes()
_RCON = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36]


def _expand_key(key: bytes) -> list[bytes]:
    words = [list(key[i:i + 4]) for i in range(0, 16, 4)]
    for i in range(4, 44):
        temp = list(words[i - 1])
        if i % 4 == 0:
            temp = temp[1:] + temp[:1]
            temp = [_SBOX[b] for b in temp]
            temp[0] ^= _RCON[i // 4 - 1]
        words.append([words[i - 4][j] ^ temp[j] for j in range(4)])
    return [bytes(b for word in words[r * 4:(r + 1) * 4] for b in word)
            for r in range(11)]


def _decrypt_block(block: bytes, round_keys: list[bytes]) -> bytes:
    # State is column-major: state[row + 4*col].
    state = [b ^ k for b, k in zip(block, round_keys[10])]
    for rnd in range(9, 0, -1):
        # InvShiftRows + InvSubBytes
        state = [_INV_SBOX[state[row + 4 * ((col - row) % 4)]]
                 for col in range(4) for row in range(4)]
        # AddRoundKey (reorder back to column-major indexing)
        state = [state[col * 4 + row] ^ round_keys[rnd][row + 4 * col]
                 for col in range(4) for row in range(4)]
        state = [state[col * 4 + row] for col in range(4) for row in range(4)]
        # InvMixColumns
        mixed = [0] * 16
        for col in range(4):
            a = state[4 * col:4 * col + 4]
            mixed[4 * col + 0] = (_gf_mul(a[0], 14) ^ _gf_mul(a[1], 11)
                                  ^ _gf_mul(a[2], 13) ^ _gf_mul(a[3], 9))
            mixed[4 * col + 1] = (_gf_mul(a[0], 9) ^ _gf_mul(a[1], 14)
                                  ^ _gf_mul(a[2], 11) ^ _gf_mul(a[3], 13))
            mixed[4 * col + 2] = (_gf_mul(a[0], 13) ^ _gf_mul(a[1], 9)
                                  ^ _gf_mul(a[2], 14) ^ _gf_mul(a[3], 11))
            mixed[4 * col + 3] = (_gf_mul(a[0], 11) ^ _gf_mul(a[1], 13)
                                  ^ _gf_mul(a[2], 9) ^ _gf_mul(a[3], 14))
        state = mixed
    state = [_INV_SBOX[state[row + 4 * ((col - row) % 4)]]
             for col in range(4) for row in range(4)]
    state = [state[col * 4 + row] for col in range(4) for row in range(4)]
    return bytes(b ^ k for b, k in zip(state, round_keys[0]))


def _aes_cbc_decrypt(key: bytes, iv: bytes, ciphertext: bytes) -> bytes:
    if not ciphertext or len(ciphertext) % 16:
        raise LegacyDecryptError("legacy sealed data is malformed")
    round_keys = _expand_key(key)
    out = bytearray()
    previous = iv
    for offset in range(0, len(ciphertext), 16):
        block = ciphertext[offset:offset + 16]
        plain = _decrypt_block(block, round_keys)
        out.extend(p ^ c for p, c in zip(plain, previous))
        previous = block
    pad = out[-1]
    if pad < 1 or pad > 16 or out[-pad:] != bytes([pad]) * pad:
        raise LegacyDecryptError("legacy sealed data is malformed")
    return bytes(out[:-pad])


# --------------------------------------------------------------- Fernet
def decrypt_legacy(value: str, key: str | None) -> str:
    """Decrypt one ``enc:v1:`` value. Plaintext passes through."""
    if not is_legacy_encrypted(value):
        return value or ""
    if not key:
        raise LegacyDecryptError(
            "sealed content was written by the removed v10.2 "
            "encryption feature and cannot be read without its key")
    try:
        raw_key = base64.urlsafe_b64decode(key.strip().encode("ascii"))
        token = base64.urlsafe_b64decode(
            value[len(PREFIX):].encode("ascii"))
    except (binascii.Error, ValueError, UnicodeEncodeError) as exc:
        raise LegacyDecryptError(
            "legacy sealed data or its key is malformed") from exc
    if len(raw_key) != 32 or len(token) < 1 + 8 + 16 + 16 + 32 \
            or token[0] != 0x80:
        raise LegacyDecryptError("legacy sealed data is malformed")
    signing_key, encryption_key = raw_key[:16], raw_key[16:]
    body, mac = token[:-32], token[-32:]
    expected = hmac.new(signing_key, body, hashlib.sha256).digest()
    if not hmac.compare_digest(mac, expected):
        raise LegacyDecryptError(
            "legacy sealed data does not verify (wrong key or "
            "tampered data)")
    iv, ciphertext = body[9:25], body[25:]
    try:
        return _aes_cbc_decrypt(encryption_key, iv, ciphertext).decode("utf-8")
    except UnicodeDecodeError as exc:
        raise LegacyDecryptError("legacy sealed data is malformed") from exc


def count_legacy(name: str, data: dict) -> int:
    if name not in SEALED_FIELDS or not isinstance(data, dict):
        return 0
    list_key, field = SEALED_FIELDS[name]
    return sum(
        1 for item in data.get(list_key) or []
        if isinstance(item, dict) and is_legacy_encrypted(item.get(field)))


def decrypt_store(name: str, data: dict, key: str | None) -> tuple[dict, int]:
    """Deep-copy `data` with legacy ciphertext decrypted to
    plaintext. Raises LegacyDecryptError (changing nothing) when
    any value cannot be read."""
    if name not in SEALED_FIELDS or not isinstance(data, dict):
        return data, 0
    list_key, field = SEALED_FIELDS[name]
    if not isinstance(data.get(list_key), list):
        return data, 0
    out = copy.deepcopy(data)
    changed = 0
    for item in out[list_key]:
        if isinstance(item, dict) and is_legacy_encrypted(item.get(field)):
            item[field] = decrypt_legacy(item[field], key)
            changed += 1
    return out, changed
