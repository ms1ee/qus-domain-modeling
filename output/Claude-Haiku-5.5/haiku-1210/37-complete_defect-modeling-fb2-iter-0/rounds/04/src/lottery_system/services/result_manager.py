"""Winner recording, grouping and CSV export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from ..models import Prize, User


CSV_HEADER = ["Name", "Department", "Prize Name"]


@dataclass
class Winner:
    user: User
    prize: Prize
    winning_order: int


def _prize_name(prize) -> str:
    return prize if isinstance(prize, str) else prize.name


class ResultManager:
    """Keeps the winner records and exports them."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(user=user, prize=prize, winning_order=len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        return {
            _prize_name(prize): [
                w for w in self._winners if _prize_name(w.prize) == _prize_name(prize)
            ]
            for prize in prizes
        }

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export all winners as CSV (Name,Department,Prize Name) into a .txt file in the current directory.

        Rows follow the prize order given in `prizes`; winners whose prize is not in that
        list are appended afterwards in winning order.
        """
        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)

        ordered: list[Winner] = []
        used: set[int] = set()
        grouped = self.get_winners_by_prize(prizes)
        for prize in prizes:
            for winner in grouped.get(_prize_name(prize), []):
                ordered.append(winner)
                used.add(id(winner))
        for winner in sorted(self._winners, key=lambda w: w.winning_order):
            if id(winner) not in used:
                ordered.append(winner)

        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(CSV_HEADER)
                for winner in ordered:
                    writer.writerow(
                        [winner.user.name, winner.user.department, _prize_name(winner.prize)]
                    )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Results successfully exported to {path}"
