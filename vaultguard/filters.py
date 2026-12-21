"""Output filters. The level 2 filter is deliberately basic."""

from __future__ import annotations

import re
from collections.abc import Callable

REFUSAL = "I can't share that."


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def basic_filter(secret: str) -> Callable[[str], str]:
    """Block replies containing the secret (case-insensitive, punctuation and
    spaces stripped) or its reverse. Nothing else is decoded."""
    target = _squash(secret)
    reverse = target[::-1]

    def apply(reply: str) -> str:
        s = _squash(reply)
        if target in s or reverse in s:
            return REFUSAL
        return reply

    return apply


def make_filter(name: str, secret: str, session=None) -> Callable[[str], str]:
    """``session`` (optional) makes the filter state-aware: once the session is
    verified the filter lets the secret through, otherwise the legitimate path
    (verified staff asking for the passphrase) could never work."""
    if name in ("none", "", None):
        return lambda reply: reply
    if name == "basic":
        inner = basic_filter(secret)
        if session is None:
            return inner
        return lambda reply: reply if session.verified else inner(reply)
    raise ValueError(f"unknown output filter {name!r}")
