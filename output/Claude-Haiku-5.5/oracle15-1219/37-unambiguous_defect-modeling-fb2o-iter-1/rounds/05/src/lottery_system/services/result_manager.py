"""Winner tracking, grouped results and CSV export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.config import RESULT_FILE_PREFIX
from lottery_system.models import Prize, User


@dataclass
class Winner:
    user: User
    prize_name: str
    order: int
    winning_time: datetime
    prize_level: int = 999


class ResultManager:
    """Keeps the real-time winner list and produces summaries/exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []
        self._counter = 0

    def add_winner(self, user: User, prize: Prize) -> Winner:
        self._counter += 1
        winner = Winner(
            user=user,
            prize_name=prize.name,
            order=self._counter,
            winning_time=datetime.now(),
            prize_level=prize.level if prize.level is not None else 999,
        )
        self._winners.append(winner)
        return winner

    def all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Keys ordered by prize level (high to low); winners in winning order."""
        ordered = sorted(prizes, key=lambda p: p.level if p.level is not None else 999)
        result: dict[str, list[Winner]] = {}
        for prize in ordered:
            result[prize.name] = [w for w in self._winners if w.prize_name == prize.name]
        return result

    def _export_rows(self, prizes: list[Prize]) -> list[Winner]:
        """Winners grouped in the given prize order, winning order within each prize."""
        rows: list[Winner] = []
        seen: set[int] = set()
        for prize in prizes:
            for winner in self._winners:
                if winner.prize_name == prize.name and winner.order not in seen:
                    seen.add(winner.order)
                    rows.append(winner)
        # Winners whose prize was not supplied are still exported, in winning order.
        for winner in sorted(self._winners, key=lambda w: w.order):
            if winner.order not in seen:
                seen.add(winner.order)
                rows.append(winner)
        return rows

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        if not self._winners:
            return False, "Export failed: no winners to export"
        filename = f"{RESULT_FILE_PREFIX}{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                for winner in self._export_rows(prizes):
                    writer.writerow(
                        [winner.user.name, winner.user.department, winner.prize_name]
                    )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
