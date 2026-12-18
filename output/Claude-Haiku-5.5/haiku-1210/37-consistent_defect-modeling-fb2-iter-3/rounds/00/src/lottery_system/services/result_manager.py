"""Winner tracking, summary and export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


@dataclass
class Winner:
    user: User
    prize_name: str
    winning_order: int
    winning_time: datetime


def prize_level(name: str) -> int:
    """Map prize name to level: First=1, Second=2, Third=3, others=4."""
    lowered = name.strip().lower()
    if lowered.startswith("first"):
        return 1
    if lowered.startswith("second"):
        return 2
    if lowered.startswith("third"):
        return 3
    return 4


class ResultManager:
    """Keeps the winner list and produces summaries and exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(
            user=user,
            prize_name=prize.name,
            winning_order=len(self._winners) + 1,
            winning_time=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name.

        Prizes are ordered by level (high to low), then by their position in the
        given list. Winners within a prize are ordered by winning order.
        """
        ordered_indexes = sorted(
            range(len(prizes)),
            key=lambda i: (prize_level(prizes[i].name), i),
        )
        result: dict[str, list[Winner]] = {}
        for index in ordered_indexes:
            prize_name = prizes[index].name
            if prize_name in result:
                continue
            winners = [w for w in self._winners if w.prize_name == prize_name]
            winners.sort(key=lambda w: w.winning_order)
            result[prize_name] = winners
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list to current_dir/awards_result_YYYYMMDD.txt as CSV."""
        now = datetime.now()
        path = os.path.join(os.getcwd(), f"awards_result_{now.strftime('%Y%m%d')}.txt")
        grouped = self.get_winners_by_prize(prizes)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for prize_name, winners in grouped.items():
                    for winner in winners:
                        writer.writerow(
                            [
                                winner.user.name,
                                winner.user.department,
                                prize_name,
                                winner.winning_time.strftime("%Y-%m-%d %H:%M:%S"),
                            ]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
