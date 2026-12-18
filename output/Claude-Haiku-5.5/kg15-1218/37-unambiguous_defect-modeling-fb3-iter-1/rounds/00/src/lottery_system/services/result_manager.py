from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User

EXPORT_HEADER = ["Prize Name", "Name", "Department", "Winning Order", "Winning Time"]


@dataclass
class Winner:
    user: User
    prize: Prize
    winning_order: int
    winning_time: datetime


def sorted_prizes(prizes: list[Prize]) -> list[Prize]:
    """Prize level from high to low; addition order preserved within a level."""
    return sorted(prizes, key=lambda prize: prize.level)


class ResultManager:
    """Keeps the winner list and handles result summaries and export."""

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

    def get_winner_names(self) -> set[str]:
        return {winner.user.name for winner in self._winners}

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        result: dict[str, list[Winner]] = {}
        for prize in sorted_prizes(prizes):
            result.setdefault(prize.name, [])
        for winner in self._winners:
            result.setdefault(winner.prize.name, []).append(winner)
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        by_prize = self.get_winners_by_prize(prizes)
        rows = [winner for winners in by_prize.values() for winner in winners]
        if not rows:
            return False, "No winners to export; nothing was written."

        file_name = f"awards_result_{datetime.now():%Y%m%d}.txt"
        file_path = os.path.join(os.getcwd(), file_name)
        try:
            with open(file_path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(EXPORT_HEADER)
                for winner in rows:
                    writer.writerow([
                        winner.prize.name,
                        winner.user.name,
                        winner.user.department,
                        winner.winning_order,
                        winner.winning_time.strftime("%Y-%m-%d %H:%M:%S"),
                    ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Results successfully exported to {file_path}"
