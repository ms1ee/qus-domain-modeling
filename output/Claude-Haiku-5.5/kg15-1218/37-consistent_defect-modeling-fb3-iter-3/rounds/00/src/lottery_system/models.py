from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class User:
    """A participant in the lottery."""
    name: str
    department: str


@dataclass
class Prize:
    """A prize configured for a lottery round.

    avoid_groups: list of department group names whose members are drawn last.
    associated_drawer: name of the lottery person for this prize (or None).
    level: 1 = First, 2 = Second, 3 = Third, 0 = custom (lowest priority in summaries).
    """
    name: str
    quantity: int
    avoid_groups: list[str]
    associated_drawer: Optional[str]
    level: int = 0
