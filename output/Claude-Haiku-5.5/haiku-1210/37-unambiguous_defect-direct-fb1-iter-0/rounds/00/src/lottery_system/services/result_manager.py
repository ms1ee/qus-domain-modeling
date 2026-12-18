"""Winner recording, summary grouping and CSV export."""

import csv
import datetime
import os
from dataclasses import dataclass
from typing import Union

from lottery_system.models import Prize, User

_LEVEL_PREFIXES = (
    ("First Prize", 1),
    ("Second Prize", 2),
    ("Third Prize", 3),
)


def prize_level(name: str) -> int:
    """Return numeric prize level (smaller is higher). Unknown prizes rank last."""
    for prefix, level in _LEVEL_PREFIXES:
        if name.startswith(prefix):
            return level
    return len(_LEVEL_PREFIXES) + 1


@dataclass(frozen=True)
class Winner:
    """A winning record."""

    user: User
    prize_name: str
    sequence: int


class ResultManager:
    """Keeps the winner list in winning order."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Union[Prize, str]) -> None:
        prize_name = prize.name if isinstance(prize, Prize) else str(prize)
        self._winners.append(Winner(user=user, prize_name=prize_name, sequence=len(self._winners) + 1))

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def _ordered_prizes(self, prizes: list[Prize]) -> list[Prize]:
        # Stable sort: prize level from high to low, addition order within the same level.
        return sorted(prizes, key=lambda prize: prize_level(prize.name))

    def _winners_for(self, prize_name: str) -> list[Winner]:
        return [winner for winner in self._winners if winner.prize_name == prize_name]

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name, ordered by prize level (high to low), then winning order."""
        result: dict[str, list[Winner]] = {}
        for prize in self._ordered_prizes(prizes):
            result[prize.name] = self._winners_for(prize.name)
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list to awards_result_YYYYMMDD.txt in the current directory."""
        file_name = f"awards_result_{datetime.date.today():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), file_name)
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Prize Name", "Winner Name", "Department", "Draw Order"])
                for prize in self._ordered_prizes(prizes):
                    for winner in self._winners_for(prize.name):
                        writer.writerow(
                            [winner.prize_name, winner.user.name, winner.user.department, winner.sequence]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
