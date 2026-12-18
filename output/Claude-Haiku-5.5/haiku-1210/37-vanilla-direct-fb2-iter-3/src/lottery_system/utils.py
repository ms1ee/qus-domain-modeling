"""Shared helper functions."""

from __future__ import annotations

import re

_ORDINAL_RANKS = {
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
    "sixth": 6,
    "seventh": 7,
    "eighth": 8,
    "ninth": 9,
    "tenth": 10,
}


def normalize(text: str) -> str:
    """Normalize a name/department for case- and whitespace-insensitive comparison."""
    return " ".join(str(text).split()).casefold()


def same_name(a: str | None, b: str | None) -> bool:
    """Return True if both values are present and refer to the same normalized name."""
    if a is None or b is None:
        return False
    return normalize(a) == normalize(b)


def prize_level_rank(name: str) -> int:
    """Return a numeric level for a prize name: 'First ...' -> 1, 'Second ...' -> 2, etc.

    Lower numbers are higher prize levels. Names without an ordinal get a low rank.
    """
    for word in re.findall(r"[a-z]+", name.casefold()):
        if word in _ORDINAL_RANKS:
            return _ORDINAL_RANKS[word]
    return len(_ORDINAL_RANKS) + 1


def ordinal(number: int) -> str:
    """Return the English ordinal form of a positive integer, e.g. 1 -> '1st'."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"
