"""Winner recording, grouping and CSV export."""
from __future__ import annotations

import csv
import os
from dataclasses import dataclass, field
from datetime import datetime

from lottery_system.models import Prize, User, prize_level


@dataclass
class Winner:
    """A winning record. sequence_number is the overall winning order (1-based)."""

    user: User
    prize_name: str
    sequence_number: int
    winning_time: datetime = field(default_factory=datetime.now)


class ResultManager:
    """Keeps all winners in winning order and produces summaries/exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(user=user, prize_name=prize.name, sequence_number=len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name, ordered by prize level (high to low), then by winning order."""
        ordered = sorted(enumerate(prizes), key=lambda item: (prize_level(item[1].name), item[0]))
        grouped: dict[str, list[Winner]] = {}
        for _, prize in ordered:
            grouped[prize.name] = [w for w in self._winners if w.prize_name == prize.name]
        return grouped

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the complete winner list to current_dir/awards_result_YYYYMMDD.txt in CSV format.

        The 'Winning Time' column holds the overall winning order number.
        """
        grouped = self.get_winners_by_prize(prizes)
        rows = [w for winners in grouped.values() for w in winners]
        if not rows:
            return False, "No winners to export."

        filename = f"awards_result_{datetime.now().strftime('%Y%m%d')}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for winner in rows:
                    writer.writerow(
                        [winner.user.name, winner.user.department, winner.prize_name, winner.sequence_number]
                    )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Results successfully exported to {path}"
