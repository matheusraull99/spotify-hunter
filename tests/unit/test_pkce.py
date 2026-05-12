from __future__ import annotations

import base64
import hashlib

import pytest

from spotify_hunter.auth.pkce import generate_code_challenge, generate_code_verifier


def test_verifier_length_within_rfc_bounds() -> None:
    for length in (43, 64, 96, 128):
        v = generate_code_verifier(length)
        assert len(v) == length


@pytest.mark.parametrize("length", [0, 42, 129, 256])
def test_verifier_rejects_invalid_lengths(length: int) -> None:
    with pytest.raises(ValueError, match="code_verifier length"):
        generate_code_verifier(length)


def test_verifier_uses_urlsafe_alphabet() -> None:
    v = generate_code_verifier(64)
    allowed = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")
    assert set(v).issubset(allowed)


def test_challenge_is_s256_of_verifier() -> None:
    verifier = "x" * 64
    expected = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )
    assert generate_code_challenge(verifier) == expected


def test_challenge_has_no_padding() -> None:
    assert "=" not in generate_code_challenge("any-verifier-string-here-with-enough-length")
