"""Data models shared by all lottery system modules."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class User:
    """A participant of the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that can be drawn in one lottery round.

    avoid_groups: department groups whose members are not eligible for this prize.
    associated_drawer: the lottery person bound to this prize (e.g. "Li Bin"), or None.
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
