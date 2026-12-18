"""Domain models for the team building lottery system."""

from __future__ import annotations

from dataclasses import dataclass

CHENG_RU_GROUP = "Cheng Ru group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"

UNRANKED_LEVEL = 99


@dataclass(frozen=True)
class User:
    """A participant in the team building event."""

    name: str
    department: str


class Prize:
    """A prize that is drawn in one lottery round."""

    _LEVEL_PREFIXES = (
        ("first prize", 1),
        ("second prize", 2),
        ("third prize", 3),
    )

    def __init__(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> None:
        self.name = name
        self.quantity = quantity
        self.avoid_groups: list[str] = list(avoid_groups) if avoid_groups else []
        self.associated_drawer: str | None = associated_drawer

    def level_rank(self) -> int:
        """Return the prize level rank; smaller means higher level.

        Preset names such as 'First Prize - ...' map to 1, 2, 3.
        Custom prizes are unranked and keep their addition order when sorted.
        """
        lowered = self.name.strip().lower()
        for prefix, rank in self._LEVEL_PREFIXES:
            if lowered.startswith(prefix):
                return rank
        return UNRANKED_LEVEL

    def __repr__(self) -> str:
        return (
            f"Prize(name={self.name!r}, quantity={self.quantity!r}, "
            f"avoid_groups={self.avoid_groups!r}, "
            f"associated_drawer={self.associated_drawer!r})"
        )


def sort_prizes_by_level(prizes: list[Prize]) -> list[Prize]:
    """Return prizes sorted from highest to lowest level (stable)."""
    return sorted(prizes, key=lambda prize: prize.level_rank())
