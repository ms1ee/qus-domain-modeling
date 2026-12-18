"""Winner tracking, grouping and CSV export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize_name: str
    draw_order: int


class ResultManager:
    """Keeps the winner list and exports it."""

    def __init__(self):
        self._winners: list[Winner] = []

    @property
    def winners(self) -> list[Winner]:
        return list(self._winners)

    def has_won(self, name: str) -> bool:
        return any(w.user.name == name for w in self._winners)

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner. The same person cannot win twice."""
        if self.has_won(user.name):
            raise ValueError(f"{user.name} has already won a prize")
        prize_name = prize.name if isinstance(prize, Prize) else str(prize)
        winner = Winner(user=user, prize_name=prize_name, draw_order=len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    def get_winners_by_prize(self, prizes) -> dict[str, list[Winner]]:
        """Group winners by prize name, following the given prize order."""
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            name = prize.name if isinstance(prize, Prize) else str(prize)
            result[name] = [w for w in self._winners if w.prize_name == name]
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        """Export the complete winner list as CSV to the current directory.

        Rows are grouped by prize (in prize order) with columns:
        Prize Name, Name, Department.
        """
        filename = f"awards_result_{datetime.now().strftime('%Y%m%d')}.txt"
        path = os.path.join(os.getcwd(), filename)
        grouped = self.get_winners_by_prize(prizes)
        rows: list[Winner] = []
        for winners in grouped.values():
            rows.extend(winners)
        known = set(grouped.keys())
        rows.extend(w for w in self._winners if w.prize_name not in known)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(["Prize Name", "Name", "Department"])
                for winner in rows:
                    writer.writerow([
                        winner.prize_name,
                        winner.user.name,
                        winner.user.department,
                    ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
