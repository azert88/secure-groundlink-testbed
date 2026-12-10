"""End-of-pass marker: the last envelope of a pass says how many frames it had, optionally signed at the source.

  body = "TSE-END1" (8) | frame count u64 (8) [ | Ed25519 signature (64) ]
  signature over  context || session id || frame count || hash of the previous envelope

It travels inside the normal HMAC envelope (trust/envelope.py, unchanged). Without it a cut pass looks complete.
The signature closes a second gap: the HMAC key is shared, so a compromised station can forge frames, but not this
signature, whose private key stays at the source. Each envelope holds the hash of the one before, so the signature
covers every frame back to the last lost one (`signed_from` in the receiver's result).
"""

from __future__ import annotations

from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization

MAGIC = b"TSE-END1"
CONTEXT = b"tsyp14-groundlink/v1/pass-end"
SHORT, SIGNED = 16, 80                    # body length without / with signature


def _message(sid: bytes, count: int, prev: bytes) -> bytes:
    return CONTEXT + sid + count.to_bytes(8, "big") + prev


def body(sid: bytes, count: int, prev: bytes, private_key=None) -> bytes:
    b = MAGIC + count.to_bytes(8, "big")
    return b + private_key.sign(_message(sid, count, prev)) if private_key else b


def is_end(b: bytes) -> bool:
    return b[:len(MAGIC)] == MAGIC and len(b) in (SHORT, SIGNED)


def check(b: bytes, sid: bytes, counter: int, prev: bytes, public_key=None) -> str:
    """ok | unsigned | not_checked (signed, no key to check it) | bad."""
    count = int.from_bytes(b[len(MAGIC):SHORT], "big")
    if count != counter:
        return "bad"
    if public_key is None:
        return "not_checked" if len(b) == SIGNED else "unsigned"
    if len(b) != SIGNED:
        return "bad"
    try:
        public_key.verify(b[SHORT:], _message(sid, count, prev))
        return "ok"
    except InvalidSignature:
        return "bad"


def load_private(path: str | Path):
    return serialization.load_pem_private_key(Path(path).read_bytes(), password=None)


def load_public(path: str | Path):
    return serialization.load_pem_public_key(Path(path).read_bytes())
