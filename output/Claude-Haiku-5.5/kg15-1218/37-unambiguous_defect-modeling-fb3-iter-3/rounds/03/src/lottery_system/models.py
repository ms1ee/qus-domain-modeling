"""Core domain models used across the lottery system."""

import re

DEFAULT_PRIZE_LEVEL = 99

_ORDINAL_LEVELS = {"first": 1, "second": 2, "third": 3}
_ORDINAL_PATTERN = re.compile(r"\b(first|second|third)\b", re.IGNORECASE)


def normalize(text):
    """Normalize a name or group for case-insensitive, whitespace-insensitive comparison."""
    return " ".join(str(text).split()).casefold()


def level_from_name(name):
    """Derive a prize level from its name (First=1, Second=2, Third=3); default otherwise."""
    match = _ORDINAL_PATTERN.search(str(name))
    if match:
        return _ORDINAL_LEVELS[match.group(1).lower()]
    return DEFAULT_PRIZE_LEVEL


class User:
    """A participant of the team building event."""

    def __init__(self, name, department, line_number=0):
        self.name = name
        self.department = department
        self.line_number = line_number

    def __repr__(self):
        return f"User(name={self.name!r}, department={self.department!r}, line_number={self.line_number})"

    def __eq__(self, other):
        if not isinstance(other, User):
            return NotImplemented
        return normalize(self.name) == normalize(other.name) and normalize(self.department) == normalize(other.department)

    def __hash__(self):
        return hash((normalize(self.name), normalize(self.department)))


class Prize:
    """A prize that is drawn in one lottery round."""

    def __init__(self, name, quantity, avoid_groups=None, associated_drawer=None):
        self.name = name
        self.quantity = quantity
        self.avoid_groups = list(avoid_groups) if avoid_groups else []
        self.associated_drawer = associated_drawer
        # Lower level number means a higher prize (1 = highest).
        self.level = level_from_name(name)

    def __repr__(self):
        return (
            f"Prize(name={self.name!r}, quantity={self.quantity}, "
            f"avoid_groups={self.avoid_groups!r}, associated_drawer={self.associated_drawer!r})"
        )
