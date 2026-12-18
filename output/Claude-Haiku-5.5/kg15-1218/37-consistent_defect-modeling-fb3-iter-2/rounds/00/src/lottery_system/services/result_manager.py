"""Winner recording, grouping and CSV-style export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User

CSV_HEADER = ["Name", "Department", "Prize Name", "Winning Time"]
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


@dataclass
class Winner:
    """A single winning record."""

    user: User
    prize: Prize
    winning_time: datetime
    winning_order: int


class ResultManager:
    """Keeps the winner list in real time and exports it."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []
        self._order_counter = 0

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner for a prize."""
        self._order_counter += 1
        winner = Winner(user, prize, datetime.now(), self._order_counter)
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        """Return all winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name; each list is in winning order."""
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            result.setdefault(prize.name, [])
        for winner in sorted(self._winners, key=lambda w: w.winning_order):
            if winner.prize.name in result:
                result[winner.prize.name].append(winner)
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list to ./awards_result_YYYYMMDD.txt in CSV format.

        Rows are ordered by prize level (high to low), then winning order.
        """
        ordered = sorted(prizes, key=lambda p: p.level)
        grouped = self.get_winners_by_prize(ordered)
        file_name = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), file_name)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(CSV_HEADER)
                for prize in ordered:
                    for winner in grouped.get(prize.name, []):
                        writer.writerow([
                            winner.user.name,
                            winner.user.department,
                            prize.name,
                            winner.winning_time.strftime(TIME_FORMAT),
                        ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Results successfully exported to {path}"
