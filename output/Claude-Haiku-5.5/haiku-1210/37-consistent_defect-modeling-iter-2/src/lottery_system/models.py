"""Domain models and shared constants for the lottery system."""
from __future__ import annotations

from dataclasses import dataclass, field

LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
CHENG_RU_KEYWORD = "cheng ru"


def normalize(text: str | None) -> str:
    """Normalize a name or group label for case/whitespace-insensitive comparison."""
    if not text:
        return ""
    return " ".join(str(text).split()).casefold()


def is_cheng_ru(department: str | None) -> bool:
    """Return True if the department belongs to the Cheng Ru group."""
    return CHENG_RU_KEYWORD in normalize(department)


@dataclass(frozen=True)
class User:
    """A participant of the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize in the lottery library."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None

    @property
    def level(self) -> int:
        """Prize rank: 1 = First, 2 = Second, 3 = Third, 99 = custom (lowest)."""
        lowered = normalize(self.name)
        if lowered.startswith("first"):
            return 1
        if lowered.startswith("second"):
            return 2
        if lowered.startswith("third"):
            return 3
        return 99

    def describe_rules(self) -> str:
        """Human readable description of the rules applied to this prize."""
        drawer = self.associated_drawer or "None (open draw)"
        parts = [f"Lottery person: {drawer}"]
        if normalize(self.associated_drawer) == normalize(LI_BIN):
            parts.append("Only previous winners are excluded (avoidance groups not applied)")
        else:
            parts.append("Previous winners are excluded")
            groups = self.avoid_groups or []
            if groups:
                parts.append("Avoidance groups (drawn last): " + ", ".join(groups))
            if normalize(self.associated_drawer) == normalize(MA_JIAQI):
                parts.append("Fallback: Cheng Ru group protection may apply")
        return "; ".join(parts)
