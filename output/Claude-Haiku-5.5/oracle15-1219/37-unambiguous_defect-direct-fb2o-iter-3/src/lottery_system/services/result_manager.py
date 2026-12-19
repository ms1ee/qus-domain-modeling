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

    def _ordered_winners(self, prizes):
        """All recorded winners: known prizes by level, then winning order; unknown prizes last."""
        ordered_names = []
        for prize in self._sorted_prizes(prizes):
            if prize.name not in ordered_names:
                ordered_names.append(prize.name)

        rows = []
        for prize_name in ordered_names:
            rows.extend(w for w in self._winners if w.prize_name == prize_name)
        known = set(ordered_names)
        rows.extend(w for w in self._winners if w.prize_name not in known)
        return rows

    def export_to_csv(self, prizes):
        """Export the complete winner list to awards_result_YYYYMMDD.txt in the
        current directory as CSV.

        Columns: Prize Name, Name, Department, Winning Order (order within prize).

        Returns (success, message).
        """
        rows = self._ordered_winners(prizes)

        per_prize_counter = {}
        filename = os.path.join(os.getcwd(), f"awards_result_{datetime.now():%Y%m%d}.txt")
        try:
            with open(filename, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Prize Name", "Name", "Department", "Winning Order"])
                for winner in rows:
                    per_prize_counter[winner.prize_name] = (
                        per_prize_counter.get(winner.prize_name, 0) + 1
                    )
                    writer.writerow([
                        winner.prize_name,
                        winner.user.name,
                        winner.user.department,
                        per_prize_counter[winner.prize_name],
                    ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {filename}"
