"""Winner recording and export."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from lottery_system.models import Prize, User


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize_name: str
    winning_order: int
    winning_time: datetime


class ResultManager:
    """Stores winners and produces ordered summaries and exports."""

    CSV_HEADER = ["Name", "Department", "Prize Name", "Winning Time"]

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner for the given prize."""
        winner = Winner(
            user=user,
            prize_name=prize.name,
            winning_order=len(self._winners) + 1,
            winning_time=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize, prizes ordered by level (high to low).

        Winners inside each prize are in winning time order.
        """
        ordered = sorted(prizes, key=lambda p: p.level)
        result: dict[str, list[Winner]] = {}
        for prize in ordered:
            result[prize.name] = [w for w in self._winners if w.prize_name == prize.name]
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list to awards_result_YYYYMMDD.txt in the current directory."""
        winners_map = self.get_winners_by_prize(prizes)
        rows = [record for records in winners_map.values() for record in records]
        if not rows:
            return False, "No winners to export."

        stamp = datetime.now().strftime("%Y%m%d")
        path = Path.cwd() / f"awards_result_{stamp}.txt"
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(self.CSV_HEADER)
                for record in rows:
                    writer.writerow(
                        [
                            record.user.name,
                            record.user.department,
                            record.prize_name,
                            record.winning_time.strftime("%Y-%m-%d %H:%M:%S"),
                        ]
                    )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
