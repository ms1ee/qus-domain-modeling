"""Winner recording, ordering, and CSV-style export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User, prize_level


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize: Prize
    winning_order: int
    winning_time: str


def sort_prizes_by_level(prizes: list[Prize]) -> list[Prize]:
    """Sort prizes by level from high to low; ties keep their configured order."""
    indexed = sorted(
        enumerate(prizes),
        key=lambda item: (prize_level(item[1].name), item[0]),
    )
    return [prize for _, prize in indexed]


class ResultManager:
    """Keeps the complete winner list for the current lottery session."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []
        self._order_counter = 0

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner in winning order."""
        self._order_counter += 1
        winner = Winner(
            user=user,
            prize=prize,
            winning_order=self._order_counter,
            winning_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        """All winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name, ordered by prize level (high to low), then
        by winning order within each prize."""
        result: dict[str, list[Winner]] = {}
        for prize in sort_prizes_by_level(prizes):
            if prize.name in result:
                continue
            matches = [w for w in self._winners if w.prize.name == prize.name]
            result[prize.name] = sorted(matches, key=lambda w: w.winning_order)
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list to current_dir/awards_result_YYYYMMDD.txt in CSV format."""
        grouped = self.get_winners_by_prize(prizes)
        rows = [winner for winners in grouped.values() for winner in winners]
        if not rows:
            return False, "No winners to export."

        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for winner in rows:
                    writer.writerow(
                        [
                            winner.user.name,
                            winner.user.department,
                            winner.prize.name,
                            winner.winning_time,
                        ]
                    )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
