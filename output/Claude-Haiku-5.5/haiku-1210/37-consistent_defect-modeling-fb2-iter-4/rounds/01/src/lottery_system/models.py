"""Core data models for the lottery system."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class User:
    """A participant in the lottery (name and department group)."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize configured for a lottery round.

    avoid_groups: department names whose members are drawn only after other members.
    associated_drawer: the lottery person bound to this prize (e.g. "Li Bin"), or None.
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None


_LEVEL_WORDS = {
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


def prize_level(prize_name: str) -> int:
    """Return the prize level derived from its name (1 = highest).

    Names containing an ordinal word such as 'First', 'Second' or 'Third' get
    that level. Other names get a low priority value (99) so they are listed last.
    """
    for word in prize_name.lower().replace("-", " ").split():
        if word in _LEVEL_WORDS:
            return _LEVEL_WORDS[word]
    return 99
