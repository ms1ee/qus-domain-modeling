"""Core data models for the lottery system."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from lottery_system.config import CHENG_RU_GROUP, LI_BIN, MA_JIAQI


UNRANKED_LEVEL = 999
_LEVEL_WORDS = {"first": 1, "second": 2, "third": 3}


def normalize(text: str) -> str:
    """Normalize a name or group for case-insensitive comparison."""
    return " ".join(text.split()).casefold()


def same_name(a: str, b: str) -> bool:
    """Return True if two names/groups are equal after normalization."""
    return normalize(a) == normalize(b)


def parse_prize_level(name: str) -> int:
    """Derive prize level (1 = highest) from a name such as 'First Prize - ...'."""
    lowered = name.lower()
    for word, level in _LEVEL_WORDS.items():
        if re.search(rf"\b{word}\s+prize\b", lowered):
            return level
    return UNRANKED_LEVEL


@dataclass(frozen=True)
class User:
    """A participant of the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize configured for one lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
    level: int | None = None

    def __post_init__(self) -> None:
        self.avoid_groups = list(self.avoid_groups or [])
        if self.level is None:
            self.level = parse_prize_level(self.name)

    @property
    def rule_description(self) -> str:
        """Human-readable description of the rules applied to this prize."""
        parts = ["previous winners excluded"]
        drawer = self.associated_drawer
        if drawer and same_name(drawer, LI_BIN):
            parts.append("relaxed filtering (avoidance groups not applied)")
        elif self.avoid_groups:
            parts.append("avoid groups: " + ", ".join(self.avoid_groups))
        if drawer:
            parts.append(f"lottery person: {drawer}")
        if drawer and same_name(drawer, MA_JIAQI):
            parts.append(f"{CHENG_RU_GROUP} protection fallback applies if triggered")
        return "; ".join(parts)
