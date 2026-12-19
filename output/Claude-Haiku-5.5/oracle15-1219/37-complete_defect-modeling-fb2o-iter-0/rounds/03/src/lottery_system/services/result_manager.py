"""Winner recording, grouping and CSV export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import User


@dataclass
class Winner:
    user: User
    prize_name: str
    winning_order: int
    drawn_at: datetime


class ResultManager:
    """Keeps the complete winner list for the session."""

    def __init__(self):
        self._winners = []

    def add_winner(self, user, prize):
        winner = Winner(
            user=user,
            prize_name=prize.name,
            winning_order=len(self._winners) + 1,
            drawn_at=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_winners(self):
        return list(self._winners)

    def get_winners_by_prize(self, prizes):
        """Return {prize name: [Winner, ...]} in winning order for each prize."""
        result = {}
        for prize in prizes:
            result[prize.name] = [w for w in self._winners if w.prize_name == prize.name]
        return result

    def export_to_csv(self, prizes):
        """Export the complete winner list to current_dir/awards_result_YYYYMMDD.txt
        in CSV format (LF line endings), one row per winner in winning order.

        Columns: Winning Order, Name, Department, Prize Name.

        Returns (success, message).
        """
        now = datetime.now()
        file_path = os.path.join(os.getcwd(), f"awards_result_{now:%Y%m%d}.txt")
        try:
            with open(file_path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(["Winning Order", "Name", "Department", "Prize Name"])
                for winner in sorted(self._winners, key=lambda w: w.winning_order):
                    writer.writerow([
                        winner.winning_order,
                        winner.user.name,
                        winner.user.department,
                        winner.prize_name,
                    ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {file_path}"
