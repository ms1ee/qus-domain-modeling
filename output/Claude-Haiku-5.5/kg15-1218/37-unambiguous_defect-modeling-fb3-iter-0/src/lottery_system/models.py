"""Core data models for the lottery system."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class User:
    """A team member participating in the lottery."""

    name: str
    department: str


def infer_prize_level(name: str) -> int:
    """Infer the prize level from the prize name.

    Lower numbers mean higher prizes: First = 1, Second = 2, Third = 3,
    anything else (custom prizes) = 4.
    """
    lowered = str(name).strip().lower()
    if lowered.startswith("first"):
        return 1
    if lowered.startswith("second"):
        return 2
    if lowered.startswith("third"):
        return 3
    return 4


@dataclass
class Prize:
    """A prize that is drawn in one lottery round.

    avoid_groups: department names whose members may not win this prize.
    associated_drawer: the lottery person bound to this prize (or None).
    level: prize level, 1 being the highest. Inferred from the name if omitted.
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
    level: int | None = None

    def __post_init__(self) -> None:
        if self.avoid_groups is None:
            self.avoid_groups = []
        else:
            self.avoid_groups = list(self.avoid_groups)
        if self.level is None:
            self.level = infer_prize_level(self.name)
