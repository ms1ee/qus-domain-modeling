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
            name = getattr(prize, "name", prize)
            result[name] = [w for w in self._winners if w.prize_name == name]
        return result

    def get_sorted_winners(self) -> list[Winner]:
        """Winners sorted by prize level (high to low), then winning order."""
        return sorted(self._winners, key=lambda w: (w.prize_level, w.order))

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the complete winner list to ``awards_result_YYYYMMDD.txt`` in the current directory.

        The file is CSV with the columns: Name, Department, Prize Name.
        Rows are ordered by prize level (high to low), then winning order.
        ``prizes`` may contain Prize objects or plain prize names; it is used
        only to refine prize levels, and every recorded winner is exported.
        """
        now = datetime.now()
        path = os.path.join(os.getcwd(), f"awards_result_{now:%Y%m%d}.txt")

        level_by_name: dict[str, int] = {}
        for prize in prizes or []:
            name = getattr(prize, "name", prize)
            level = getattr(prize, "level", None)
            if isinstance(level, int):
                level_by_name.setdefault(str(name), level)

        rows = sorted(
            self._winners,
            key=lambda w: (level_by_name.get(w.prize_name, w.prize_level), w.order),
        )
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(["Name", "Department", "Prize Name"])
                for winner in rows:
                    writer.writerow(
                        [winner.user.name, winner.user.department, winner.prize_name]
                    )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
