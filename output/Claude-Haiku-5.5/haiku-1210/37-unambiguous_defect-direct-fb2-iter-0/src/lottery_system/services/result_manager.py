"""Winner recording, grouping, sorting and export."""

from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User

_LEVEL_RANKS = {"first": 1, "second": 2, "third": 3}
_UNKNOWN_RANK = 1000
_EXPORT_HEADER = ["Name", "Department", "Prize"]


def prize_level_rank(prize_name: str) -> int:
    """Lower value means higher prize level (First < Second < Third < others)."""
    words = re.findall(r"[a-z]+", prize_name.lower())
    for keyword, rank in _LEVEL_RANKS.items():
        if keyword in words:
            return rank
    return _UNKNOWN_RANK


def sort_prizes_by_level(prizes: list[Prize]) -> list[Prize]:
    """Sort prizes from highest to lowest level (stable for equal levels)."""
    return sorted(prizes, key=lambda prize: prize_level_rank(prize.name))


@dataclass(frozen=True)
class Winner:
    user: User
    prize_name: str
    sequence: int  # global winning order, starting at 1


class ResultManager:
    """Keeps the winner list and produces summaries and exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize | str) -> Winner:
        prize_name = prize.name if isinstance(prize, Prize) else str(prize)
        winner = Winner(user=user, prize_name=prize_name, sequence=len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Return winners grouped by prize name, ordered by prize level (high to low).
        Winners inside each prize are in winning order."""
        result: dict[str, list[Winner]] = {}
        for prize in sort_prizes_by_level(prizes):
            if prize.name in result:
                continue
            result[prize.name] = [w for w in self._winners if w.prize_name == prize.name]
        return result

    def _ordered_winners(self, prizes: list[Prize]) -> list[Winner]:
        """All recorded winners: prize level high to low, winning order within a prize.
        Prizes not present in ``prizes`` are included after the known ones."""
        known_names = [prize.name for prize in sort_prizes_by_level(prizes)]
        for winner in self._winners:
            if winner.prize_name not in known_names:
                known_names.append(winner.prize_name)
        ordered_names: list[str] = []
        for name in known_names:
            if name not in ordered_names:
                ordered_names.append(name)
        ordered_names.sort(key=prize_level_rank)  # stable: keeps first-seen order for ties
        result: list[Winner] = []
        for name in ordered_names:
            result.extend(sorted(
                (w for w in self._winners if w.prize_name == name),
                key=lambda w: w.sequence,
            ))
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the complete winner list to awards_result_YYYYMMDD.txt in the current directory.

        CSV with a header row (Name, Department, Prize), then one record per winner.
        Plain UTF-8 without BOM, LF line endings.
        """
        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(_EXPORT_HEADER)
                for winner in self._ordered_winners(prizes):
                    writer.writerow([winner.user.name, winner.user.department, winner.prize_name])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Results successfully exported to {path}"
