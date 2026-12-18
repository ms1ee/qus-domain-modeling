"""Winner recording, grouping, sorting and CSV export."""

import csv
import datetime
import os
from dataclasses import dataclass

from lottery_system.models import Prize, User, prize_level


@dataclass
class Winner:
    user: User
    prize_name: str
    winning_order: int
    winning_time: datetime.datetime


class ResultManager:
    """Keeps the real-time winner list and produces summaries and exports."""

    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user, prize):
        prize_name = prize.name if isinstance(prize, Prize) else str(prize)
        winner = Winner(
            user=user,
            prize_name=prize_name,
            winning_order=len(self._winners) + 1,
            winning_time=datetime.datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_winners(self):
        return list(self._winners)

    def get_winners_by_prize(self, prizes):
        grouped = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            if winner.prize_name in grouped:
                grouped[winner.prize_name].append(winner)
        return grouped

    def get_sorted_winners(self, prizes):
        """Sorted by prize level (high to low), then by winning order."""
        level_of = {prize.name: prize.level for prize in prizes}
        return sorted(
            self._winners,
            key=lambda w: (level_of.get(w.prize_name, prize_level(w.prize_name)), w.winning_order),
        )

    def export_to_csv(self, prizes):
        today = datetime.date.today()
        path = os.path.join(os.getcwd(), f"awards_result_{today:%Y%m%d}.txt")
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for winner in self.get_sorted_winners(prizes):
                    writer.writerow([
                        winner.user.name,
                        winner.user.department,
                        winner.prize_name,
                        winner.winning_time.strftime("%Y-%m-%d %H:%M:%S"),
                    ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
