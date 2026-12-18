"""Winner recording, grouping and CSV export."""

from __future__ import annotations

import csv
import datetime
import os
from dataclasses import dataclass

from lottery_system.models import Prize, User


@dataclass(frozen=True)
class Winner:
    """A winning record: who won which prize."""

    user: User
    prize_name: str


class ResultManager:
    """Keeps the winner records and exports them."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize | str) -> None:
        """Record a winner for a prize."""
        prize_name = prize.name if isinstance(prize, Prize) else str(prize)
        self._winners.append(Winner(user, prize_name))

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name, following the given prize list."""
        grouped: dict[str, list[Winner]] = {}
        for prize in prizes:
            grouped[prize.name] = [w for w in self._winners if w.prize_name == prize.name]
        return grouped

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the complete winner list to current_dir/awards_result_YYYYMMDD.txt (CSV format)."""
        filename = f"awards_result_{datetime.date.today():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            grouped = self.get_winners_by_prize(prizes)
            known_names = {prize.name for prize in prizes}
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(["Name", "Department", "Prize"])
                for prize in prizes:
                    for winner in grouped.get(prize.name, []):
                        writer.writerow([winner.user.name, winner.user.department, prize.name])
                for winner in self._winners:
                    if winner.prize_name not in known_names:
                        writer.writerow(
                            [winner.user.name, winner.user.department, winner.prize_name]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
