"""Winner recording, summary and CSV-style export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


@dataclass
class Winner:
    """A single winning record."""

    user: User
    prize_name: str
    prize_level: int
    order: int
    timestamp: datetime


class ResultManager:
    """Keeps the winner list and produces summaries and exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(
            user=user,
            prize_name=prize.name,
            prize_level=prize.level if prize.level is not None else 4,
            order=len(self._winners) + 1,
            timestamp=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Map each prize name to its winners, in winning order."""
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            result[prize.name] = [w for w in self._winners if w.prize_name == prize.name]
        return result

    def get_sorted_winners(self) -> list[Winner]:
        """Winners sorted by prize level (high to low), then winning order."""
        return sorted(self._winners, key=lambda w: (w.prize_level, w.order))

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list to ``awards_result_YYYYMMDD.txt`` in the current directory."""
        now = datetime.now()
        path = os.path.join(os.getcwd(), f"awards_result_{now:%Y%m%d}.txt")
        allowed = {prize.name for prize in prizes}
        rows = [w for w in self.get_sorted_winners() if w.prize_name in allowed]
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(
                    ["Prize Level", "Prize Name", "Winning Order", "Name", "Department", "Winning Time"]
                )
                for winner in rows:
                    writer.writerow(
                        [
                            winner.prize_level,
                            winner.prize_name,
                            winner.order,
                            winner.user.name,
                            winner.user.department,
                            winner.timestamp.isoformat(timespec="seconds"),
                        ]
                    )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
