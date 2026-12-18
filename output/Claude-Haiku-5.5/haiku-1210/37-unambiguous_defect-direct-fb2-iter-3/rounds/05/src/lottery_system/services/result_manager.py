"""Winner records, grouped result summaries and CSV export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import date

from lottery_system.models import Prize, User


@dataclass
class Winner:
    """A single winning record."""

    user: User
    prize: Prize

    @property
    def prize_name(self) -> str:
        return self.prize.name


def prize_level_rank(name: str) -> int:
    """Return a sort rank so that higher prize levels come first."""
    lowered = (name or "").casefold()
    if "first" in lowered:
        return 1
    if "second" in lowered:
        return 2
    if "third" in lowered:
        return 3
    return 99


class ResultManager:
    """Keeps the winner list in winning order and produces summaries."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(user=user, prize=prize)
        self._winners.append(winner)
        return winner

    def all_winners(self) -> list[Winner]:
        """Return all winners in the order they were drawn."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name, ordered from high to low prize level.

        Within the same prize, winners keep their winning time order.
        """
        ordered = sorted(prizes, key=lambda prize: prize_level_rank(prize.name))
        grouped: dict[str, list[Winner]] = {prize.name: [] for prize in ordered}
        for winner in self._winners:
            if winner.prize.name in grouped:
                grouped[winner.prize.name].append(winner)
        return grouped

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the complete winner list to current_dir/awards_result_YYYYMMDD.txt.

        The file is CSV with the header: Prize Name,Name,Department.
        Rows are grouped by prize level (high to low), then by winning order.
        """
        filename = f"awards_result_{date.today():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            grouped = self.get_winners_by_prize(prizes)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(["Prize Name", "Name", "Department"])
                for prize_name, winners in grouped.items():
                    for winner in winners:
                        writer.writerow([prize_name, winner.user.name, winner.user.department])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
