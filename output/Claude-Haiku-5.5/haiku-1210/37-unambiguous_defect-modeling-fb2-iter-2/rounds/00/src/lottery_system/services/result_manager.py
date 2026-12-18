"""Winner recording, grouping and CSV-format export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime


@dataclass
class Winner:
    """A winning record."""

    user: object
    prize: object
    winning_order: int
    won_at: datetime


class ResultManager:
    """Keeps the winner list and exports it."""

    def __init__(self):
        self._winners = []

    def add_winner(self, user, prize):
        """Record a winner for a prize and return the Winner."""
        winner = Winner(
            user=user,
            prize=prize,
            winning_order=len(self._winners) + 1,
            won_at=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self):
        """Return all winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes):
        """Return {prize name: [Winner, ...]} ordered by prize level (high to low).

        Within a prize, winners are in winning time order.
        """
        ordered_prizes = sorted(prizes, key=lambda p: -p.level)  # stable sort
        result = {}
        for prize in ordered_prizes:
            result[prize.name] = [
                w for w in self._winners if w.prize.name == prize.name
            ]
        return result

    def export_to_csv(self, prizes):
        """Export winners to current_dir/awards_result_YYYYMMDD.txt in CSV format.

        Returns (success, message).
        """
        if not self._winners:
            return False, "No winners to export."

        stamp = datetime.now().strftime("%Y%m%d")
        path = os.path.join(os.getcwd(), f"awards_result_{stamp}.txt")
        grouped = self.get_winners_by_prize(prizes)
        try:
            with open(path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(
                    ["Prize Level", "Prize Name", "Winning Order",
                     "Name", "Department", "Won At"]
                )
                for prize_name, winners in grouped.items():
                    for winner in winners:
                        writer.writerow([
                            winner.prize.level,
                            prize_name,
                            winner.winning_order,
                            winner.user.name,
                            winner.user.department,
                            winner.won_at.strftime("%Y-%m-%d %H:%M:%S"),
                        ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
