"""Winner tracking, grouping and CSV-style export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Tuple

from lottery_system.models import Prize, User


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize: Prize
    winning_order: int = 0


class ResultManager:
    """Maintains the winner list and exports results."""

    def __init__(self):
        self._winners: List[Winner] = []
        self._won_names = set()

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner. The same person cannot win twice."""
        if user.name in self._won_names:
            raise ValueError(f"'{user.name}' has already won a prize.")
        winner = Winner(user=user, prize=prize, winning_order=len(self._winners) + 1)
        self._winners.append(winner)
        self._won_names.add(user.name)
        return winner

    def get_all_winners(self) -> List[Winner]:
        """All winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> Dict[str, List[Winner]]:
        """Group winners by prize name, following the given prize order."""
        grouped: Dict[str, List[Winner]] = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            grouped.setdefault(winner.prize.name, []).append(winner)
        return grouped

    def export_to_csv(self, prizes) -> Tuple[bool, str]:
        """Export the complete winner list to <cwd>/awards_result_YYYYMMDD.txt in CSV format.

        The first line is the header Name,Department,Prize. Winners follow,
        grouped by prize in the given prize order.
        """
        try:
            path = self._build_export_path()
            grouped = self.get_winners_by_prize(prizes)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(["Name", "Department", "Prize"])
                for winners in grouped.values():
                    for winner in winners:
                        writer.writerow([winner.user.name, winner.user.department,
                                         winner.prize.name])
            return True, f"Winner list successfully exported to {path}"
        except OSError as exc:
            return False, f"Export failed: {exc}"

    @staticmethod
    def _build_export_path() -> str:
        date_part = datetime.now().strftime("%Y%m%d")
        return os.path.join(os.getcwd(), f"awards_result_{date_part}.txt")
