"""Winner tracking, grouping by prize and CSV export."""

from __future__ import annotations

import csv
import datetime
import os
from dataclasses import dataclass, field

from lottery_system.models import Prize, User


@dataclass
class Winner:
    user: User
    prize: Prize
    draw_order: int = 0
    win_time: datetime.datetime = field(default_factory=datetime.datetime.now)


class ResultManager:
    """Keeps the winner list and produces summaries and exports."""

    def __init__(self):
        self._winners: list[Winner] = []
        self._counter: int = 0

    def add_winner(self, user: User, prize: Prize) -> Winner:
        self._counter += 1
        winner = Winner(
            user=user,
            prize=prize,
            draw_order=self._counter,
            win_time=datetime.datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict[str, list[Winner]]:
        """Group winners by prize name, prizes ordered by level (high to low).
        Winners within a prize are ordered by winning time."""
        ordered = sorted(prizes, key=lambda p: p.level)
        result: dict[str, list[Winner]] = {}
        for prize in ordered:
            matched = [w for w in self._winners if w.prize.name == prize.name]
            result[prize.name] = sorted(matched, key=lambda w: w.draw_order)
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        today = datetime.date.today().strftime("%Y%m%d")
        path = os.path.join(os.getcwd(), f"awards_result_{today}.txt")
        try:
            grouped = self.get_winners_by_prize(prizes)
            ordered = sorted(prizes, key=lambda p: p.level)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(
                    ["Prize Level", "Prize Name", "Prize Order", "Name", "Department", "Win Time"]
                )
                for prize in ordered:
                    for index, winner in enumerate(grouped.get(prize.name, []), start=1):
                        writer.writerow(
                            [
                                prize.level,
                                prize.name,
                                index,
                                winner.user.name,
                                winner.user.department,
                                winner.win_time.strftime("%Y-%m-%d %H:%M:%S"),
                            ]
                        )
            return True, f"Results successfully exported to {path}"
        except OSError as exc:
            return False, f"Export failed: {exc}"
