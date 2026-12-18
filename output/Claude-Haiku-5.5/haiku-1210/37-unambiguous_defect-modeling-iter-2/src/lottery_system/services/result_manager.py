"""Winner tracking, grouping and CSV-style export."""

from __future__ import annotations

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
    prize_level: int
    draw_order: int
    drawn_at: datetime


class ResultManager:
    """Keeps the winner list in real time and produces summaries and exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []
        self._winner_names: set[str] = set()
        self.last_export_path: str | None = None

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner. Raises ValueError if the person already won."""
        if user.name in self._winner_names:
            raise ValueError(f"{user.name} has already won a prize")
        winner = Winner(
            user=user,
            prize_name=prize.name,
            prize_level=prize.level,
            draw_order=len(self._winners) + 1,
            drawn_at=datetime.now(),
        )
        self._winners.append(winner)
        self._winner_names.add(user.name)
        return winner

    def _sorted_prizes(self, prizes: list[Prize]) -> list[Prize]:
        indexed = list(enumerate(prizes))
        indexed.sort(key=lambda item: (item[1].level, item[0]))
        return [prize for _, prize in indexed]

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name, ordered by prize level (high to low).

        Winners within a prize are ordered by winning time.
        """
        result: dict[str, list[Winner]] = {}
        for prize in self._sorted_prizes(prizes):
            if prize.name in result:
                continue
            winners = [w for w in self._winners if w.prize_name == prize.name]
            winners.sort(key=lambda w: w.draw_order)
            result[prize.name] = winners
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list to current_dir/awards_result_YYYYMMDD.txt."""
        now = datetime.now()
        path = os.path.join(os.getcwd(), f"awards_result_{now:%Y%m%d}.txt")
        grouped = self.get_winners_by_prize(prizes)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(
                    ["Prize Level", "Prize Name", "Draw Order", "Name", "Department", "Drawn At"]
                )
                for prize_name, winners in grouped.items():
                    for winner in winners:
                        writer.writerow(
                            [
                                winner.prize_level,
                                prize_name,
                                winner.draw_order,
                                winner.user.name,
                                winner.user.department,
                                winner.drawn_at.strftime("%Y-%m-%d %H:%M:%S"),
                            ]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        self.last_export_path = path
        return True, f"Winner list successfully exported to {path}"
