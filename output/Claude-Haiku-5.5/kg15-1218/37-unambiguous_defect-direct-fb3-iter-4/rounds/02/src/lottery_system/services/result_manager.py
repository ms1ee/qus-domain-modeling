"""Winner recording, grouped summaries and CSV-style export."""

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize: Prize
    order: int


def prize_level(name: str) -> int:
    """Return numeric prize level: First=1, Second=2, Third=3, others=4."""
    lower = name.lower()
    if re.search(r"\b(first|1st|grand)\b", lower):
        return 1
    if re.search(r"\b(second|2nd)\b", lower):
        return 2
    if re.search(r"\b(third|3rd)\b", lower):
        return 3
    return 4


def sort_prizes_by_level(prizes) -> list[Prize]:
    """Sort prizes from high to low level; addition order preserved within a level."""
    return sorted(prizes, key=lambda p: prize_level(p.name))


class ResultManager:
    """Keeps the complete winner list in winning order."""

    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user, prize):
        winner = Winner(user=user, prize=prize, order=len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict:
        """Return winners grouped by prize name, ordered by prize level then winning time."""
        result: dict[str, list[Winner]] = {}
        for prize in sort_prizes_by_level(prizes):
            result[prize.name] = [w for w in self._winners if w.prize.name == prize.name]
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        """Export the winner list to current_dir/awards_result_YYYYMMDD.txt in CSV format.

        Columns: Name, Department, Prize Name. Rows ordered by prize level (high to low),
        then winning time order within the same prize.
        """
        filename = f"awards_result_{datetime.now().strftime('%Y%m%d')}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            grouped = self.get_winners_by_prize(prizes)
            with open(path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(["Name", "Department", "Prize Name"])
                for prize_name, winners in grouped.items():
                    for w in winners:
                        writer.writerow([w.user.name, w.user.department, prize_name])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
