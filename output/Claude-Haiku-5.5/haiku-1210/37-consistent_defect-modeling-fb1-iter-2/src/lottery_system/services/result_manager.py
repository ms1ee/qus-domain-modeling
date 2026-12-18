"""Winner recording, summary grouping and CSV/TXT export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


@dataclass
class Winner:
    user: User
    prize: Prize
    winning_time: datetime
    winning_order: int


class ResultManager:
    def __init__(self):
        self._winners: list[Winner] = []
        self._won_names: set[str] = set()

    def add_winner(self, user: User, prize: Prize) -> Winner:
        if user.name in self._won_names:
            raise ValueError(f"{user.name} has already won a prize.")
        winner = Winner(
            user=user,
            prize=prize,
            winning_time=datetime.now(),
            winning_order=len(self._winners) + 1,
        )
        self._winners.append(winner)
        self._won_names.add(user.name)
        return winner

    def has_won(self, user: User) -> bool:
        return user.name in self._won_names

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict:
        """Group winners by prize, ordered by prize level (high to low).

        Within each prize, winners are in winning time order.
        """
        indexed = list(enumerate(prizes))
        indexed.sort(key=lambda item: (item[1].level, item[0]))
        result: dict[str, list[Winner]] = {}
        for _, prize in indexed:
            result[prize.name] = [
                w for w in self._winners if w.prize.name == prize.name
            ]
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        grouped = self.get_winners_by_prize(prizes)
        file_name = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), file_name)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for prize_name, winners in grouped.items():
                    for winner in winners:
                        writer.writerow([
                            winner.user.name,
                            winner.user.department,
                            prize_name,
                            winner.winning_time.strftime("%Y-%m-%d %H:%M:%S"),
                        ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Result successfully exported to {path}"
