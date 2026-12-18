"""Winner recording, grouping and CSV export."""

import csv
import datetime
import os
from dataclasses import dataclass

from lottery_system.models import User


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize_name: str


class ResultManager:
    """Keeps the winner list and produces summaries and exports."""

    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user, prize):
        """Record a winner for the given prize."""
        self._winners.append(Winner(user, prize.name))

    def get_winners(self):
        """Return all winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes):
        """Return a dict mapping prize name -> list of Winner, in the given prize order."""
        return {
            prize.name: [winner for winner in self._winners if winner.prize_name == prize.name]
            for prize in prizes
        }

    def export_to_csv(self, prizes):
        """Export the winner list to current_dir/awards_result_YYYYMMDD.txt in CSV format.

        Returns (success, message).
        """
        filename = f"awards_result_{datetime.date.today():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize"])
                for prize_name, winners in self.get_winners_by_prize(prizes).items():
                    for winner in winners:
                        writer.writerow([winner.user.name, winner.user.department, prize_name])
        except OSError as exc:
            return False, f"Export failed: cannot write '{path}': {exc}"
        return True, f"Winner list successfully exported to {path}"
