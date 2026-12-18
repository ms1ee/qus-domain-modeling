"""Winner recording, grouping and CSV-style export."""
from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize_name: str
    prize_level: int
    winning_order: int
    win_time: datetime


class ResultManager:
    """Keeps all winners and produces summaries and exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(
            user=user,
            prize_name=prize.name,
            prize_level=prize.level,
            winning_order=len(self._winners) + 1,
            win_time=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Map prize name -> winners of that prize, in winning order."""
        return {
            prize.name: [w for w in self._winners if w.prize_name == prize.name]
            for prize in prizes
        }

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export all winners to current_dir/awards_result_YYYYMMDD.txt as CSV."""
        if not self._winners:
            return False, "No winners to export."
        ordered_prizes = sorted(prizes, key=lambda p: p.level)
        grouped = self.get_winners_by_prize(ordered_prizes)
        file_name = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), file_name)
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(
                    ["Prize Level", "Prize Name", "Winning Order", "Name", "Department", "Win Time"]
                )
                for prize in ordered_prizes:
                    for winner in grouped.get(prize.name, []):
                        writer.writerow([
                            prize.level,
                            winner.prize_name,
                            winner.winning_order,
                            winner.user.name,
                            winner.user.department,
                            winner.win_time.isoformat(timespec="seconds"),
                        ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Results successfully exported to {path}"
