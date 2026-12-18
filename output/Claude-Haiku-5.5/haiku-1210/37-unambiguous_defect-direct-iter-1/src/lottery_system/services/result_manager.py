"""Winner recording, grouping and CSV export."""
from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User, sort_prizes_by_level


@dataclass
class Winner:
    """A recorded winning result."""

    user: User
    prize_name: str
    sequence: int  # global winning order (1-based)


def _prize_name(prize) -> str:
    return prize.name if isinstance(prize, Prize) or hasattr(prize, "name") else str(prize)


class ResultManager:
    """Stores winners and produces summaries and exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize | str) -> Winner:
        winner = Winner(user=user, prize_name=_prize_name(prize), sequence=len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Map each prize name to its winners in winning order."""
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            name = _prize_name(prize)
            result[name] = [winner for winner in self._winners if winner.prize_name == name]
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export winners to current_dir/awards_result_YYYYMMDD.txt in CSV format."""
        if not self._winners:
            return False, "No winners to export yet."
        sorted_prizes = sort_prizes_by_level(prizes)
        by_prize = self.get_winners_by_prize(sorted_prizes)
        file_path = os.path.join(os.getcwd(), f"awards_result_{datetime.now():%Y%m%d}.txt")
        try:
            with open(file_path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Prize", "Winner", "Department", "Order"])
                for prize in sorted_prizes:
                    for order, winner in enumerate(by_prize.get(prize.name, []), start=1):
                        writer.writerow([prize.name, winner.user.name, winner.user.department, order])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Results successfully exported to {file_path}"
