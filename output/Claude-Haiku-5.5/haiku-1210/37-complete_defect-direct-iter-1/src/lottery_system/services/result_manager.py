"""Winner recording, grouping and CSV export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


@dataclass
class Winner:
    user: User
    prize: Prize


class ResultManager:
    """Keeps the winner list in winning order."""

    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(user, prize)
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        result: dict[str, list[Winner]] = {p.name: [] for p in prizes}
        for winner in self._winners:
            result.setdefault(winner.prize.name, []).append(winner)
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list as CSV to <cwd>/awards_result_YYYYMMDD.txt."""
        try:
            stamp = datetime.now().strftime("%Y%m%d")
            path = os.path.join(os.getcwd(), f"awards_result_{stamp}.txt")
            by_prize = self.get_winners_by_prize(prizes)
            with open(path, "w", encoding="utf-8", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(["Name", "Department", "Prize"])
                for prize_name, winners in by_prize.items():
                    for w in winners:
                        writer.writerow([w.user.name, w.user.department, prize_name])
            return True, f"Winner list successfully exported to {path}"
        except OSError as exc:
            return False, f"Export failed: {exc}"
