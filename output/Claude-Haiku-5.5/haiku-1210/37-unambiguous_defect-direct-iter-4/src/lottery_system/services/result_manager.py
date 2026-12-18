"""Winner recording, grouping and CSV export."""

import csv
import datetime
import os
from dataclasses import dataclass

from lottery_system.models import Prize, User


@dataclass
class Winner:
    user: User
    prize: Prize


def prize_level(name: str) -> int:
    """Return a sortable level: 1 = highest (First), 3 = lowest (Third)."""
    lower = (name or "").casefold()
    if "first" in lower:
        return 1
    if "second" in lower:
        return 2
    if "third" in lower:
        return 3
    return 99


class ResultManager:
    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(user=user, prize=prize)
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def _ordered_prizes(self, prizes: list[Prize]) -> list[Prize]:
        return sorted(prizes, key=lambda p: prize_level(p.name))

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name, ordered by prize level (high to low);
        winners within a prize are in winning time order."""
        result: dict[str, list[Winner]] = {}
        for prize in self._ordered_prizes(prizes):
            if prize.name in result:
                continue
            result[prize.name] = [w for w in self._winners if w.prize.name == prize.name]
        for winner in self._winners:
            if winner.prize.name not in result:
                result[winner.prize.name] = [
                    w for w in self._winners if w.prize.name == winner.prize.name
                ]
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        date_str = datetime.date.today().strftime("%Y%m%d")
        path = os.path.join(os.getcwd(), f"awards_result_{date_str}.txt")
        grouped = self.get_winners_by_prize(prizes)
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Prize Name", "Winning Order", "Name", "Department"])
                for prize_name, winners in grouped.items():
                    for order, winner in enumerate(winners, start=1):
                        writer.writerow(
                            [prize_name, order, winner.user.name, winner.user.department]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
