"""Winner recording, grouping and CSV export."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from ..models import Prize, User

CSV_HEADER = ["Name", "Department", "Prize Name"]


def _prize_name_of(prize) -> str:
    """Accept either a Prize object or a plain prize name string."""
    if isinstance(prize, str):
        return prize
    return prize.name


@dataclass(frozen=True)
class Winner:
    """A winning record."""

    user: User
    prize_name: str


class ResultManager:
    """Stores all winners of the lottery session."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize | str) -> None:
        self._winners.append(Winner(user, _prize_name_of(prize)))

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Map each prize name to its winners, preserving the prize order."""
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            name = _prize_name_of(prize)
            result[name] = [w for w in self._winners if w.prize_name == name]
        return result

    def _ordered_winners(self, prizes: list[Prize]) -> list[Winner]:
        """Winners ordered by prize sequence first; any winner not matching a prize is kept."""
        ordered: list[Winner] = []
        used: set[int] = set()
        for prize in prizes:
            name = _prize_name_of(prize)
            for index, winner in enumerate(self._winners):
                if index not in used and winner.prize_name == name:
                    ordered.append(winner)
                    used.add(index)
        for index, winner in enumerate(self._winners):
            if index not in used:
                ordered.append(winner)
        return ordered

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the complete winner list as CSV to current_dir/awards_result_YYYYMMDD.txt."""
        stamp = date.today().strftime("%Y%m%d")
        path = Path.cwd() / f"awards_result_{stamp}.txt"
        try:
            with open(path, "w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh, lineterminator="\n")
                writer.writerow(CSV_HEADER)
                for winner in self._ordered_winners(prizes):
                    writer.writerow([winner.user.name, winner.user.department, winner.prize_name])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Result successfully exported to {path}"
