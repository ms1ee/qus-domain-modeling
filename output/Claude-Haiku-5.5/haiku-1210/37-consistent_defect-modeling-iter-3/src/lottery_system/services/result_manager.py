"""Winner recording, grouping and CSV-style export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass, field
from datetime import datetime

from lottery_system.models import Prize, User


@dataclass
class Winner:
    """A single winning record."""

    user: User
    prize: Prize
    winning_order: int = 0
    winning_time: datetime = field(default_factory=datetime.now)

    @property
    def name(self) -> str:
        return self.user.name

    @property
    def department(self) -> str:
        return self.user.department

    @property
    def prize_name(self) -> str:
        return self.prize.name


class ResultManager:
    """Keeps the winner list and exports it."""

    TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
    CSV_HEADER = ["Name", "Department", "Prize Name", "Winning Time"]

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(
            user=user,
            prize=prize,
            winning_order=len(self._winners) + 1,
            winning_time=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes):
        """Group winners by prize name, ordered by prize level (high to low).

        Within each prize, winners keep their winning time order.
        """
        result: dict[str, list[Winner]] = {}
        for prize in sorted(prizes, key=lambda p: p.level, reverse=True):
            result[prize.name] = [
                winner for winner in self._winners if winner.prize_name == prize.name
            ]
        return result

    def export_to_csv(self, prizes):
        """Export the winner list to <cwd>/awards_result_YYYYMMDD.txt.

        Returns (success, message).
        """
        now = datetime.now()
        file_path = os.path.join(os.getcwd(), f"awards_result_{now:%Y%m%d}.txt")
        try:
            grouped = self.get_winners_by_prize(prizes)
            with open(file_path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(self.CSV_HEADER)
                for winners in grouped.values():
                    for winner in winners:
                        writer.writerow([
                            winner.name,
                            winner.department,
                            winner.prize_name,
                            winner.winning_time.strftime(self.TIME_FORMAT),
                        ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {file_path}"
