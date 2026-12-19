"""Core domain models and shared helpers."""

from __future__ import annotations

from dataclasses import dataclass, field

# Lottery persons with special rules
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"
LOTTERY_PERSONS = [CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN]

# Department group protected by the fallback mechanism
CHENG_RU_GROUP = "Cheng Ru Group"

_ORDINAL_WORDS = [
    "first", "second", "third", "fourth", "fifth",
    "sixth", "seventh", "eighth", "ninth", "tenth",
]


@dataclass(frozen=True)
class User:
    """A participant of the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that is drawn in one lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None


def same_text(first: str, second: str) -> bool:
    """Case-insensitive, whitespace-tolerant comparison."""
    return " ".join(first.split()).casefold() == " ".join(second.split()).casefold()


def is_cheng_ru_member(user: User) -> bool:
    """Return True if the user belongs to the Cheng Ru group."""
    return same_text(user.department, CHENG_RU_GROUP)


def get_prize_level(prize_name: str) -> int:
    """Return the level of a prize (1 = highest). Unknown levels rank last."""
    lowered = " ".join(prize_name.split()).casefold()
    for level, word in enumerate(_ORDINAL_WORDS, start=1):
        if lowered.startswith(f"{word} prize"):
            return level
    return len(_ORDINAL_WORDS) + 1
