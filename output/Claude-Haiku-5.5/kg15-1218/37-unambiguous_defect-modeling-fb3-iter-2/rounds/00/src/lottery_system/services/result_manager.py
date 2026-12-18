"""Winner recording, grouped summaries and CSV export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User, prize_level


@dataclass
class Winner:
    """A single winning record."""

    user: User
    prize: Prize
    order: int
    winning_time: datetime

    @property
    def prize_name(self):
        return self.prize.name


class ResultManager:
    """Keeps the winner list and produces summaries and exports."""

    def __init__(self):
        self._winners = []

    def add_winner(self, user, prize):
        """Record a winner in winning order. Returns the Winner record."""
        winner = Winner(
            user=user,
            prize=prize,
            order=len(self._winners) + 1,
            winning_time=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_winners(self):
        """Return all winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes):
        """Group winners by prize name.

        Prizes are ordered by level from high to low (ties keep the given order).
        Winners within each prize are in winning order.
        Returns dict[prize name, list[Winner]].
        """
        indexed = sorted(
            enumerate(prizes),
            key=lambda pair: (prize_level(pair[1].name), pair[0]),
        )
        grouped = {}
        for _, prize in indexed:
            grouped[prize.name] = [
                winner for winner in self._winners
                if winner.prize.name == prize.name
            ]
        return grouped

    def export_to_csv(self, prizes):
        """Export the complete winner list as CSV into the current directory.

        File name: awards_result_YYYYMMDD.txt
        Returns (success, message).
        """
        now = datetime.now()
        file_name = f"awards_result_{now:%Y%m%d}.txt"
        file_path = os.path.join(os.getcwd(), file_name)
        grouped = self.get_winners_by_prize(prizes)
        try:
            with open(file_path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow([
                    "Prize Level",
                    "Prize Name",
                    "Winning Order",
                    "Winning Time",
                    "Participant Name",
                    "Department",
                ])
                for prize_name, winners in grouped.items():
                    for winner in winners:
                        writer.writerow([
                            prize_level(prize_name),
                            prize_name,
                            winner.order,
                            winner.winning_time.strftime("%Y-%m-%d %H:%M:%S"),
                            winner.user.name,
                            winner.user.department,
                        ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {file_path}"
