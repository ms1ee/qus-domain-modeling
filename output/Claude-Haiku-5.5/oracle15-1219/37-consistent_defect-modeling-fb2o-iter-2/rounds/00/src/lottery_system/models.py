"""Domain models for the team building lottery system."""

from __future__ import annotations

from dataclasses import dataclass, field

# Lottery persons with special rules
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"

# Department protected by the fallback mechanism
CHENG_RU_GROUP = "Cheng Ru Group"

# Level assigned to custom prizes (lower number = higher prize level)
CUSTOM_PRIZE_LEVEL = 100


def normalize(text: str) -> str:
    """Normalize a name or department for case/whitespace-insensitive comparison."""
    return " ".join(str(text).split()).casefold()


@dataclass(frozen=True)
class User:
    """A participant of the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that can be drawn in one lottery round.

    level: prize tier, 1 is the highest (First Prize), larger numbers are lower tiers.
    """

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
    level: int = CUSTOM_PRIZE_LEVEL

    def __post_init__(self) -> None:
        if self.avoid_groups is None:
            self.avoid_groups = []
        else:
            self.avoid_groups = list(self.avoid_groups)

    def rule_description(self) -> str:
        """Human readable description of the rules applied to this prize."""
        parts: list[str] = []
        if self.associated_drawer:
            parts.append(f"Drawer: {self.associated_drawer}")
        if self.associated_drawer == LI_BIN:
            parts.append("Special rule: only previous winners are excluded")
        else:
            parts.append("Previous winners are excluded")
            if self.avoid_groups:
                parts.append(
                    "Avoidance groups ("
                    + ", ".join(self.avoid_groups)
                    + ") are drawn after other members"
                )
        if self.associated_drawer == MA_JIAQI:
            parts.append(
                "Fallback: if neither of the last two "
                f"{CHEN_QIXIAN}/{JIN_DUO} results contained a {CHENG_RU_GROUP} member, "
                f"the pool is limited to {CHENG_RU_GROUP} members"
            )
        return "; ".join(parts)
