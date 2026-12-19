"""Winner recording, ordering, summary and CSV export."""

import csv
import datetime
import os
import re
from dataclasses import dataclass

from lottery_system.models import Prize, User


_LEVEL_PATTERNS = [
    (re.compile(r"\bfirst\b", re.IGNORECASE), 1, "First"),
    (re.compile(r"\bsecond\b", re.IGNORECASE), 2, "Second"),
    (re.compile(r"\bthird\b", re.IGNORECASE), 3, "Third"),
]


def prize_level_rank(name: str) -> int:
    """Rank a prize by its level keyword: First=1, Second=2, Third=3, other=4."""
    for pattern, rank, _ in _LEVEL_PATTERNS:
        if pattern.search(name):
            return rank
    return 4


def prize_level_label(name: str) -> str:
    """Human-readable level label for a prize name."""
    for pattern, _, label in _LEVEL_PATTERNS:
        if pattern.search(name):
            return label
    return "Other"


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize: Prize


class ResultManager:
    """Keeps the winner list and produces summaries and exports."""

    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user, prize):
        """Record a winner for a prize (in winning order)."""
        self._winners.append(Winner(user=user, prize=prize))

    def get_all_winners(self):
        """All winners in winning order (a copy)."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes):
        """Return {prize name: [Winner, ...]} in winning order for each prize."""
        result: dict[str, list[Winner]] = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            if winner.prize.name in result:
                result[winner.prize.name].append(winner)
        return result

    def sort_prizes_by_level(self, prizes):
        """Sort prizes from highest level to lowest; ties keep lottery order."""
        indexed = list(enumerate(prizes))
        indexed.sort(key=lambda item: (prize_level_rank(item[1].name), item[0]))
        return [prize for _, prize in indexed]

    def export_to_csv(self, prizes):
        """Export the winner list to current_dir/awards_result_YYYYMMDD.txt.

        Returns (success, message).
        """
        try:
            ordered = self.sort_prizes_by_level(prizes)
            grouped = self.get_winners_by_prize(ordered)
            date_str = datetime.date.today().strftime("%Y%m%d")
            path = os.path.join(os.getcwd(), f"awards_result_{date_str}.txt")
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Prize Level", "Prize Name", "Winning Order", "Name", "Department"])
                for prize in ordered:
                    for order, winner in enumerate(grouped[prize.name], 1):
                        writer.writerow([
                            prize_level_label(prize.name),
                            prize.name,
                            order,
                            winner.user.name,
                            winner.user.department,
                        ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Results successfully exported to {path}"
