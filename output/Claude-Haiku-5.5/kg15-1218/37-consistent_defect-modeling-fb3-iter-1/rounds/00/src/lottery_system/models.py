"""Domain models and shared constants for the lottery system."""

from __future__ import annotations

from dataclasses import dataclass, field

# Department / lottery person constants used by the rule engine.
CHENG_RU_GROUP = "Cheng Ru Group"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"
LOTTERY_PERSONS = (CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN)

# Lottery persons whose draw results feed the Cheng Ru group fallback check.
FALLBACK_SOURCE_PERSONS = (CHEN_QIXIAN, JIN_DUO)
# Lottery person whose prize pool may be forcibly limited by the fallback.
FALLBACK_TARGET_PERSON = MA_JIAQI


def normalize(text: str | None) -> str:
    """Normalize a text for case-insensitive, whitespace-insensitive comparison."""
    return (text or "").strip().casefold()


@dataclass(frozen=True)
class User:
    """A participant of the team building event."""

    name: str
    department: str

    def __str__(self) -> str:
        return f"{self.name} ({self.department})"


@dataclass
class Prize:
    """A prize that is drawn in a lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None


_LEVEL_KEYWORDS = (("first", 1), ("second", 2), ("third", 3))


def prize_level(name: str) -> int:
    """Return the prize level (1 = highest). Unlevelled prizes rank last."""
    lowered = normalize(name)
    for keyword, level in _LEVEL_KEYWORDS:
        if lowered.startswith(keyword):
            return level
    return 99
