"""Core domain models and shared helpers for the lottery system."""

from __future__ import annotations

from typing import Optional

CENG_RU_GROUP_NAME = "Cheng Ru Group"


def normalize(text: Optional[str]) -> str:
    """Normalize a name or group label for case-insensitive, whitespace-tolerant comparison."""
    return " ".join(str(text or "").split()).casefold()


def is_cheng_ru_group(department: Optional[str]) -> bool:
    """Return True if the department belongs to the Cheng Ru group."""
    return normalize(department) == normalize(CENG_RU_GROUP_NAME)


def parse_prize_level(name: Optional[str]) -> int:
    """Derive the prize level from its name. 1 is the highest level (First Prize)."""
    key = normalize(name)
    for prefix, level in (("first", 1), ("second", 2), ("third", 3)):
        if key.startswith(prefix):
            return level
    return 99


class User:
    """A participant in the team building lottery."""

    def __init__(self, name: str, department: str):
        self.name = name
        self.department = department

    def __repr__(self) -> str:
        return f"User(name={self.name!r}, department={self.department!r})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, User):
            return NotImplemented
        return (normalize(self.name) == normalize(other.name)
                and normalize(self.department) == normalize(other.department))

    def __hash__(self) -> int:
        return hash((normalize(self.name), normalize(self.department)))


class Prize:
    """A prize that can be drawn in one lottery round."""

    def __init__(self, name: str, quantity: int, avoid_groups=None, associated_drawer=None):
        self.name = name
        self.quantity = quantity
        self.avoid_groups: list[str] = list(avoid_groups or [])
        drawer = associated_drawer.strip() if isinstance(associated_drawer, str) else None
        self.associated_drawer: Optional[str] = drawer or None

    @property
    def level(self) -> int:
        """Prize level (1 = highest). Derived from the prize name."""
        return parse_prize_level(self.name)

    def __repr__(self) -> str:
        return (f"Prize(name={self.name!r}, quantity={self.quantity!r}, "
                f"avoid_groups={self.avoid_groups!r}, "
                f"associated_drawer={self.associated_drawer!r})")
