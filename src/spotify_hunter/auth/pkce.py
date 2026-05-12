"""PKCE primitives per RFC 7636."""

from __future__ import annotations

import base64
import hashlib
import secrets


def generate_code_verifier(length: int = 64) -> str:
    """Return a high-entropy `code_verifier` (43–128 chars, base64url alphabet)."""
    if not 43 <= length <= 128:
        raise ValueError("code_verifier length must be in [43, 128] per RFC 7636")
    raw = secrets.token_urlsafe(length)
    return raw[:length]


def generate_code_challenge(verifier: str) -> str:
    """Return the S256 `code_challenge` derived from a verifier."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
