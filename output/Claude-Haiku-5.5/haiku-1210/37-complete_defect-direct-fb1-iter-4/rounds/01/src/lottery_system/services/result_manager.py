"""Winner bookkeeping, grouping and CSV export."""
from __future__ import annotations

import csv
import datetime
import os
from dataclasses import dataclass

from lottery_system.models import Prize, User


@dataclass
class Winner:
    """A winning record: who won which prize."""

    user: User
    prize: Prize


class ResultManager:
    """Stores all winners in winning order."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> None:
        self._winners.append(Winner(user=user, prize=prize))

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name, keeping the order of ``prizes``."""
        grouped: dict[str, list[Winner]] = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            if winner.prize.name in grouped:
                grouped[winner.prize.name].append(winner)
        return grouped

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the complete winner list to ./awards_result_YYYYMMDD.txt in CSV format."""
        date_text = datetime.date.today().strftime("%Y%m%d")
        path = os.path.join(os.getcwd(), f"awards_result_{date_text}.txt")
        grouped = self.get_winners_by_prize(prizes)
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Prize", "Name", "Department"])
                for prize in prizes:
                    for winner in grouped.get(prize.name, []):
                        writer.writerow([prize.name, winner.user.name, winner.user.department])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
