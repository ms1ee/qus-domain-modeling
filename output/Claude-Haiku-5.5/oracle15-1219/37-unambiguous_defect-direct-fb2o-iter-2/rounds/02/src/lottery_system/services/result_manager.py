"""Winner recording, ordering, summary and CSV export."""

import csv
import datetime
import os
import re
from dataclasses import dataclass

from lottery_system.models import Prize, User


_LEVEL_PATTERNS = [
    (re.compile(r"\bfirst\b", re.IGNORECASE), 1),
    (re.compile(r"\bsecond\b", re.IGNORECASE), 2),
    (re.compile(r"\bthird\b", re.IGNORECASE), 3),
]


def prize_level_rank(name: str) -> int:
    """Rank a prize by its level keyword: First=1, Second=2, Third=3, other=4."""
    for pattern, rank in _LEVEL_PATTERNS:
        if pattern.search(name):
            return rank
    return 4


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
        """Export the complete winner list to current_dir/awards_result_YYYYMMDD.txt.

        The file is CSV with columns: Name, Department, Prize Name.
        Rows are ordered by prize level (high to low), then winning order.
        Returns (success, message).
        """
        try:
            ordered = self.sort_prizes_by_level(prizes)
            grouped = self.get_winners_by_prize(ordered)

            # Include winners whose prize was not in the passed list, so the
            # export is the complete winner list.
            known = {p.name for p in ordered}
            extra_prizes: list[Prize] = []
            for winner in self._winners:
                if winner.prize.name not in known:
                    known.add(winner.prize.name)
                    extra_prizes.append(winner.prize)
            ordered = ordered + self.sort_prizes_by_level(extra_prizes)
            grouped = self.get_winners_by_prize(ordered)

            date_str = datetime.date.today().strftime("%Y%m%d")
            path = os.path.join(os.getcwd(), f"awards_result_{date_str}.txt")
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name"])
                for prize in ordered:
                    for winner in grouped[prize.name]:
                        writer.writerow([
                            winner.user.name,
                            winner.user.department,
                            prize.name,
                        ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Results successfully exported to {path}"
