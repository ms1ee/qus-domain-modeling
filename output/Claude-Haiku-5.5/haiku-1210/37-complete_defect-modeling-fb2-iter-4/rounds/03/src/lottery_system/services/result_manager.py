"""Winner tracking, grouping and CSV-formatted export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.config import EXPORT_PREFIX
from lottery_system.models import Prize, User


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize: Prize
    winning_order: int


class ResultManager:
    """Keeps the winner list in winning order and exports it."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(user=user, prize=prize, winning_order=len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            result[prize.name] = [w for w in self._winners if w.prize.name == prize.name]
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the complete winner list (in winning order) as CSV content
        into current_dir/awards_result_YYYYMMDD.txt."""
        date_text = datetime.now().strftime("%Y%m%d")
        path = os.path.join(os.getcwd(), f"{EXPORT_PREFIX}{date_text}.txt")
        prize_names = {prize.name for prize in prizes}
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(["Name", "Department", "Prize Name"])
                for winner in sorted(self._winners, key=lambda w: w.winning_order):
                    if winner.prize.name in prize_names:
                        writer.writerow(
                            [winner.user.name, winner.user.department, winner.prize.name]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
