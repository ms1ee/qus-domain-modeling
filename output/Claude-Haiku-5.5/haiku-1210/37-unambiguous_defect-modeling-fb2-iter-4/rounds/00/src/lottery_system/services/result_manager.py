"""Winner recording, grouping and CSV export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass, field
from datetime import datetime

from lottery_system.models import Prize, User
from lottery_system.services.prize_manager import sort_by_level


@dataclass
class Winner:
    user: User
    prize: Prize | None = None
    winning_order: int = 0
    draw_time: datetime = field(default_factory=datetime.now)


class ResultManager:
    """Keeps the real-time winner list and produces summaries and exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> None:
        winner = Winner(user=user, prize=prize, winning_order=len(self._winners) + 1)
        self._winners.append(winner)

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            matched = [
                w for w in self._winners
                if w.prize is not None and w.prize.name == prize.name
            ]
            result[prize.name] = sorted(matched, key=lambda w: w.winning_order)
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        sorted_prizes = sort_by_level(prizes)
        grouped = self.get_winners_by_prize(sorted_prizes)
        file_name = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), file_name)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Prize Level", "Prize Name", "Winning Order", "Name", "Department"])
                for prize in sorted_prizes:
                    for winner in grouped.get(prize.name, []):
                        writer.writerow([
                            prize.level,
                            prize.name,
                            winner.winning_order,
                            winner.user.name,
                            winner.user.department,
                        ])
        except OSError as exc:
            return False, f"Export failed: cannot write '{path}': {exc}"
        return True, f"Results successfully exported to {path}"
