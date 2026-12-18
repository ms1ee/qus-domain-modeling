"""Core data models."""

from dataclasses import dataclass, field

from lottery_system.constants import CUSTOM_PRIZE_LEVEL


@dataclass(frozen=True)
class User:
    """A participant with a name and a department group."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that can be drawn in a lottery round.

    avoid_groups: list of department names whose members are drawn last.
    associated_drawer: name of the lottery person bound to this prize, or None.
    level: prize level, lower number means higher prize.
    is_preset: True if the prize comes from the preset prize library.
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
    level: int = CUSTOM_PRIZE_LEVEL
    is_preset: bool = False
