"""Core data models."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class User:
    """A participant of the lottery."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize in the lottery configuration.

    level: 1 is the highest level; lower numbers are shown first in summaries.
    sequence_number: 1-based position in the lottery round sequence.
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
    level: int = 99
    sequence_number: int = 0
    is_preset: bool = False

    def __post_init__(self) -> None:
        if self.avoid_groups is None:
            self.avoid_groups = []
        else:
            self.avoid_groups = list(self.avoid_groups)
