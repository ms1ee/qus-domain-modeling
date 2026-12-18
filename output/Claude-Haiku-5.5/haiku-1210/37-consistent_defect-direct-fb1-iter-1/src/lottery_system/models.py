"""Core data models for the lottery system."""

from __future__ import annotations

from dataclasses import dataclass, field


def normalize_group(name: str | None) -> str:
    """Normalize a department/group name for case-insensitive comparison."""
    return " ".join((name or "").split()).casefold()


@dataclass(frozen=True)
class User:
    """A participant in the lottery."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize configured for one lottery round.

    avoid_groups: department groups whose members are drawn after other members.
    associated_drawer: the lottery person bound to this prize (e.g. "Li Bin"), or None.
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
