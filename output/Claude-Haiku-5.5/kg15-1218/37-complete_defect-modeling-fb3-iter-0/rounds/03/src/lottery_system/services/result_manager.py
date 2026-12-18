"""Winner recording, grouping and CSV export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import date

from lottery_system.models import Prize, User


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize: Prize
    order: int = 0


class ResultManager:
    """Keeps the winner list and exports it."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner. Winning order is assigned automatically."""
        winner = Winner(user=user, prize=prize, order=len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        """All winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name, following the given prize list."""
        result: dict[str, list[Winner]] = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            if winner.prize.name in result:
                result[winner.prize.name].append(winner)
        return result

    def export_to_csv(
        self, prizes: list[Prize], directory: str | None = None
    ) -> tuple[bool, str]:
        """Export the complete winner list as CSV to <dir>/awards_result_YYYYMMDD.txt.

        Columns: Name,Department,Prize Name. Rows are grouped by prize in the
        given prize order, and winners within a prize are in winning order.
        Lines are terminated with '\\n'.
        """
        filename = f"awards_result_{date.today().strftime('%Y%m%d')}.txt"
        path = os.path.join(directory or os.getcwd(), filename)
        grouped = self.get_winners_by_prize(prizes)

        ordered: list[Winner] = []
        for prize in prizes:
            ordered.extend(grouped.get(prize.name, []))
        listed = {id(w) for w in ordered}
        ordered.extend(w for w in self._winners if id(w) not in listed)

        try:
            with open(path, "w", encoding="utf-8", newline="") as fh:
                writer = csv.writer(fh, lineterminator="\n")
                writer.writerow(["Name", "Department", "Prize Name"])
                for winner in ordered:
                    writer.writerow(
                        [winner.user.name, winner.user.department, winner.prize.name]
                    )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
