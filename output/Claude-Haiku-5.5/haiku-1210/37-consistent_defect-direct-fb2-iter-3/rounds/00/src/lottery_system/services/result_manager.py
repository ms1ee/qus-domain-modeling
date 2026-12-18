"""Winner recording, grouping and CSV-style export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


@dataclass
class Winner:
    user: User
    prize_name: str
    order: int
    timestamp: datetime


def _prize_rank(name: str) -> int:
    lowered = name.lower()
    for rank, keyword in enumerate(("first", "second", "third"), start=1):
        if keyword in lowered:
            return rank
    return 99


class ResultManager:
    """Keeps the complete winner list in winning order."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []
        self._counter = 0

    def add_winner(self, user: User, prize: Prize) -> None:
        self._counter += 1
        self._winners.append(Winner(user, prize.name, self._counter, datetime.now()))

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Keys are ordered from highest prize level to lowest; winners ordered by win time."""
        indexed = sorted(enumerate(prizes), key=lambda item: (_prize_rank(item[1].name), item[0]))
        result: dict[str, list[Winner]] = {}
        for _, prize in indexed:
            if prize.name in result:
                continue
            result[prize.name] = sorted(
                (winner for winner in self._winners if winner.prize_name == prize.name),
                key=lambda winner: winner.order,
            )
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        date_str = datetime.now().strftime("%Y%m%d")
        path = os.path.join(os.getcwd(), f"awards_result_{date_str}.txt")
        grouped = self.get_winners_by_prize(prizes)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for winners in grouped.values():
                    for winner in winners:
                        writer.writerow([
                            winner.user.name,
                            winner.user.department,
                            winner.prize_name,
                            winner.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                        ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
