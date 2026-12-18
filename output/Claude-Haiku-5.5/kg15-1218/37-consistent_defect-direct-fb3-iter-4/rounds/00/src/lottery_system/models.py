"""Core data models for the lottery system."""

import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class User:
    """A lottery participant."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize configured for a lottery round.

    avoid_groups: department groups whose members are drawn only after all
                  other eligible members.
    associated_drawer: the lottery person bound to this prize (or None).
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None


UNRANKED_LEVEL = 99

_LEVEL_WORDS = {
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
}
_LEVEL_PATTERN = re.compile(r"^\s*(first|second|third|fourth|fifth)\b", re.IGNORECASE)


def prize_level(name: str) -> int:
    """Return the level of a prize (1 = highest). Unranked prizes get a low rank."""
    match = _LEVEL_PATTERN.match(name or "")
    if not match:
        return UNRANKED_LEVEL
    return _LEVEL_WORDS[match.group(1).lower()]


def sort_prizes_by_level(prizes: list["Prize"]) -> list["Prize"]:
    """Sort prizes from high level to low level, keeping original order for ties."""
    indexed = list(enumerate(prizes))
    indexed.sort(key=lambda item: (prize_level(item[1].name), item[0]))
    return [prize for _, prize in indexed]
