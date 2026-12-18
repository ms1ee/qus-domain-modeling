"""Winner recording, sorting and CSV export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import date, datetime

from lottery_system.models import Prize, User, get_prize_level

EXPORT_HEADER = ["Name", "Department", "Prize Name"]


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize_name: str
    winning_order: int
    winning_time: datetime


class ResultManager:
    """Keeps the winner list and produces ordered views and exports."""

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
        """Winners grouped by prize name, ordered by prize level (high to low).

        Within each prize, winners are ordered by winning time/order.
        """
        result: dict[str, list[Winner]] = {}
        ordered_prizes = sorted(prizes, key=lambda p: get_prize_level(p.name))
        for prize in ordered_prizes:
            if prize.name in result:
                continue
            winners = [w for w in self._winners if w.prize_name == prize.name]
            winners.sort(key=lambda w: (w.winning_order, w.winning_time))
            result[prize.name] = winners
        return result

    def _ordered_winners(self, prizes: list[Prize]) -> list[Winner]:
        """All recorded winners ordered by prize level (high to low), then by
        the prize's position in ``prizes``, then by winning order.
        Winners whose prize is not in ``prizes`` are included at the end."""
        position: dict[str, int] = {}
        for index, prize in enumerate(prizes):
            position.setdefault(prize.name, index)
        fallback_position = len(prizes)

        def key(winner: Winner) -> tuple[int, int, int]:
            return (
                get_prize_level(winner.prize_name),
                position.get(winner.prize_name, fallback_position),
                winner.winning_order,
            )

        return sorted(self._winners, key=key)

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list as CSV into awards_result_YYYYMMDD.txt
        located in the current working directory.

        Columns: Name, Department, Prize Name (header row first, LF line endings).
        """
        try:
            filename = f"awards_result_{date.today():%Y%m%d}.txt"
            path = os.path.join(os.getcwd(), filename)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(EXPORT_HEADER)
                for winner in self._ordered_winners(prizes):
                    writer.writerow([
                        winner.user.name,
                        winner.user.department,
                        winner.prize_name,
                    ])
            return True, f"Winner list successfully exported to {path}"
        except OSError as exc:
            return False, f"Export failed: {exc}"
