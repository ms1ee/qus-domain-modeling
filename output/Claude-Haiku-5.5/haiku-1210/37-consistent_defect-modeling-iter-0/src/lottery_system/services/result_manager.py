"""Winner recording, grouping, summary ordering and CSV export."""
from __future__ import annotations

import csv
import os
import sys
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


@dataclass
class Winner:
    """A single winning record."""

    user: User
    prize: Prize
    winning_order: int
    winning_time: datetime

    @property
    def name(self) -> str:
        return self.user.name

    @property
    def department(self) -> str:
        return self.user.department

    @property
    def prize_name(self) -> str:
        return self.prize.name


def prize_level_key(prize: Prize) -> int:
    """Sort key: higher prizes (lower level number) first; unleveled prizes last."""
    return prize.level if prize.level is not None else sys.maxsize


class ResultManager:
    """Stores winners and produces summaries and exports."""

    CSV_HEADER = ["Name", "Department", "Prize Name", "Winning Time"]

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(
            user=user,
            prize=prize,
            winning_order=len(self._winners) + 1,
            winning_time=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        """All winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Map each prize name to its winners, in winning order."""
        result: dict[str, list[Winner]] = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            if winner.prize.name in result:
                result[winner.prize.name].append(winner)
        return result

    def get_summary(self, prizes: list[Prize]) -> list[Winner]:
        """Winners sorted by prize level (high to low), then winning order."""
        names = {prize.name for prize in prizes}
        filtered = [winner for winner in self._winners if winner.prize.name in names]
        return sorted(filtered, key=lambda w: (prize_level_key(w.prize), w.winning_order))

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the complete winner list to awards_result_YYYYMMDD.txt in the current directory."""
        now = datetime.now()
        if not self.get_summary(prizes):
            return False, "Export failed: there are no winners to export."

        file_path = os.path.join(os.getcwd(), f"awards_result_{now:%Y%m%d}.txt")
        try:
            with open(file_path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(self.CSV_HEADER)
                for winner in self.get_summary(prizes):
                    writer.writerow([
                        winner.name,
                        winner.department,
                        winner.prize_name,
                        winner.winning_time.strftime("%Y-%m-%d %H:%M:%S"),
                    ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {file_path}"
