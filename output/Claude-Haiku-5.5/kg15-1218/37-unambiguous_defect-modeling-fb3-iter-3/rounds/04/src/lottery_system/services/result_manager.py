"""Winner recording, grouped summaries and CSV-style export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import User


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize_name: str
    winning_order: int
    won_at: datetime


class ResultManager:
    """Stores winners in winning order and produces summaries."""

    def __init__(self):
        self._winners = []
        self._counts = {}

    def add_winner(self, user, prize):
        """Record a winner for the given prize. Returns the Winner."""
        order = self._counts.get(prize.name, 0) + 1
        self._counts[prize.name] = order
        winner = Winner(user, prize.name, order, datetime.now())
        self._winners.append(winner)
        return winner

    def get_winners_by_prize(self, prizes):
        """Return {prize name: [Winner, ...]} ordered by prize level (high to low).

        Within the same prize, winners are in winning time order.
        """
        result = {}
        for prize in sorted(prizes, key=lambda p: p.level):
            result[prize.name] = [w for w in self._winners if w.prize_name == prize.name]
        return result

    def export_to_csv(self, prizes):
        """Export the complete winner list to awards_result_YYYYMMDD.txt in the current directory.

        The file is CSV with columns: Name, Department, Prize Name.
        Returns (success, message).
        """
        grouped = self.get_winners_by_prize(prizes)
        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(["Name", "Department", "Prize Name"])
                for prize_name, winners in grouped.items():
                    for winner in winners:
                        writer.writerow([winner.user.name, winner.user.department, prize_name])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
