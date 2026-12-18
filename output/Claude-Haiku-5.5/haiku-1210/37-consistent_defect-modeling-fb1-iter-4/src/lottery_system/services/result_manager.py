"""Winner tracking, sorting and CSV-style export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User, prize_level


EXPORT_HEADER = ["Name", "Department", "Prize Name", "Winning Time"]
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize_name: str
    winning_order: int
    winning_time: datetime


class ResultManager:
    """Keeps all winners of the lottery in winning order."""

    def __init__(self):
        self._winners = []
        self._next_order = 1

    def add_winner(self, user, prize):
        """Record a winner for a prize and return the Winner record."""
        prize_name = prize.name if isinstance(prize, Prize) else str(prize)
        winner = Winner(
            user=user,
            prize_name=prize_name,
            winning_order=self._next_order,
            winning_time=datetime.now(),
        )
        self._next_order += 1
        self._winners.append(winner)
        return winner

    def get_winners(self):
        """Return all winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes):
        """Return a mapping of prize name to its winners (winning order preserved)."""
        grouped = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            grouped.setdefault(winner.prize_name, []).append(winner)
        return grouped

    def get_sorted_winners(self, prizes):
        """Return winners ordered by prize level (high to low), then winning order."""
        index = {prize.name: position for position, prize in enumerate(prizes)}
        fallback_index = len(prizes)
        return sorted(
            self._winners,
            key=lambda w: (
                prize_level(w.prize_name),
                index.get(w.prize_name, fallback_index),
                w.winning_order,
            ),
        )

    def export_to_csv(self, prizes, directory=None):
        """Export the sorted winner list to awards_result_YYYYMMDD.txt.

        Returns (success, message).
        """
        if not self._winners:
            return False, "No winners to export."
        now = datetime.now()
        base_dir = directory or os.getcwd()
        path = os.path.join(base_dir, f"awards_result_{now:%Y%m%d}.txt")
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(EXPORT_HEADER)
                for winner in self.get_sorted_winners(prizes):
                    writer.writerow([
                        winner.user.name,
                        winner.user.department,
                        winner.prize_name,
                        winner.winning_time.strftime(TIME_FORMAT),
                    ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
