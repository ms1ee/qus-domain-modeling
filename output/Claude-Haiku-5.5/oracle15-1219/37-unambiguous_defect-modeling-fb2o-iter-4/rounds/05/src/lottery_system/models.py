"""Domain models for the lottery system."""

from __future__ import annotations

import re


class User:
    """A participant with a name and a department group."""

    def __init__(self, name: str, department: str) -> None:
        self.name = name
        self.department = department

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, User):
            return NotImplemented
        return self.name == other.name and self.department == other.department

    def __hash__(self) -> int:
        return hash((self.name, self.department))

    def __repr__(self) -> str:
        return f"User(name={self.name!r}, department={self.department!r})"


_LEVEL_PATTERN = re.compile(r"^\s*(First|Second|Third)\b", re.IGNORECASE)
_LEVEL_VALUES = {"first": 1, "second": 2, "third": 3}
CUSTOM_PRIZE_LEVEL = 4


def prize_level(prize_name: str) -> int:
    """Return the level of a prize (1 = highest). Custom prizes rank lowest."""
    match = _LEVEL_PATTERN.match(prize_name or "")
    if match:
        return _LEVEL_VALUES[match.group(1).lower()]
    return CUSTOM_PRIZE_LEVEL


class Prize:
    """A prize with quantity, avoidance groups and an associated lottery person."""

    def __init__(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> None:
        self.name = name
        self.quantity = quantity
        self.avoid_groups: list[str] = list(avoid_groups) if avoid_groups else []
        self.associated_drawer = associated_drawer

    @property
    def level(self) -> int:
        return prize_level(self.name)

    def __repr__(self) -> str:
        return (
            f"Prize(name={self.name!r}, quantity={self.quantity!r}, "
            f"avoid_groups={self.avoid_groups!r}, "
            f"associated_drawer={self.associated_drawer!r})"
        )
