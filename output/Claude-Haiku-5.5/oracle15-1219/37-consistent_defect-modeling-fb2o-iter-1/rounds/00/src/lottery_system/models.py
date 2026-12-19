"""Domain models for the team building lottery system."""

from __future__ import annotations

from dataclasses import dataclass

LI_BIN = "Li Bin"
MA_JIAQI = "Ma Jiaqi"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
CHENG_RU_GROUP = "Cheng Ru Group"


@dataclass(frozen=True)
class User:
    """A participant in the team building lottery."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize that is drawn in one lottery round.

    avoid_groups: department groups whose members are drawn after other members.
    associated_drawer: the lottery person responsible for this prize (or None).
    """

    name: str
    quantity: int
    avoid_groups: list[str]
    associated_drawer: str | None

    @property
    def level(self) -> int:
        """Prize level derived from the prize name (1 is the highest).

        Unknown (custom) prizes get the lowest level and keep addition order
        among themselves because sorting is stable.
        """
        lowered = self.name.casefold()
        for keyword, level in (("first", 1), ("second", 2), ("third", 3)):
            if keyword in lowered:
                return level
        return 99

    @property
    def rule_description(self) -> str:
        """Human readable description of the rules applied to this prize."""
        parts: list[str] = []
        drawer = self.associated_drawer
        if drawer:
            parts.append(f"Lottery person: {drawer}.")
        else:
            parts.append("Lottery person: none (standard rules).")
        parts.append("Previous winners are excluded.")
        if drawer and drawer.casefold() == LI_BIN.casefold():
            parts.append("Avoidance groups do not apply.")
        elif self.avoid_groups:
            parts.append(
                "Avoidance groups (drawn after other members): "
                + ", ".join(self.avoid_groups)
                + "."
            )
        if drawer and drawer.casefold() == MA_JIAQI.casefold():
            parts.append(
                "Cheng Ru Group protection applies when Chen Qixian and Jin Duo "
                "draws contain no Cheng Ru Group member."
            )
        return " ".join(parts)
