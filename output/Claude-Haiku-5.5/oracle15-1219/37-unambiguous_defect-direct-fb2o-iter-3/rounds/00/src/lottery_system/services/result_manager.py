"""Winner recording, grouping and CSV export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.common import prize_level
from lottery_system.models import User


@dataclass(frozen=True)
class Winner:
    """A single winning record."""

    user: User
    prize_name: str
    sequence: int


class ResultManager:
    """Keeps the complete winner list and produces summaries and exports."""

    def __init__(self):
        self._winners = []

    def add_winner(self, user, prize):
        """Record a winner for the prize and return the Winner record."""
        winner = Winner(user=user, prize_name=prize.name,
                        sequence=len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    @staticmethod
    def _sorted_prizes(prizes):
        """Sort prizes by level from high to low, keeping sequence within a level."""
        return sorted(prizes, key=lambda p: prize_level(p.name))

    def get_winners_by_prize(self, prizes):
        """Return {prize name: [Winner, ...]} ordered by prize level, then winning order."""
        grouped = {}
        for prize in self._sorted_prizes(prizes):
            grouped[prize.name] = [w for w in self._winners if w.prize_name == prize.name]
        return grouped

    def export_to_csv(self, prizes):
        """Export the winner list to awards_result_YYYYMMDD.txt in the current directory.

        Returns (success, message).
        """
        grouped = self.get_winners_by_prize(prizes)
        if not any(grouped.values()):
            return False, "No winners to export."

        filename = os.path.join(os.getcwd(), f"awards_result_{datetime.now():%Y%m%d}.txt")
        try:
            with open(filename, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Prize Name", "Winner Name", "Department", "Winning Order"])
                for prize_name, winners in grouped.items():
                    for order, winner in enumerate(winners, start=1):
                        writer.writerow([prize_name, winner.user.name,
                                         winner.user.department, order])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {filename}"
