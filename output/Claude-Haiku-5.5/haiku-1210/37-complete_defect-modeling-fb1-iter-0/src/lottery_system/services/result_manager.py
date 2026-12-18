"""Winner tracking, result grouping and CSV export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime
from typing import Union

from lottery_system.models import Prize, User


def _prize_name(prize: Union[Prize, str]) -> str:
    """Accept either a Prize object or a prize name string."""
    if isinstance(prize, str):
        return prize
    return prize.name


@dataclass
class Winner:
    user: User
    prize: Union[Prize, str]
    winning_order: int
    won_at: datetime

    @property
    def prize_name(self) -> str:
        return _prize_name(self.prize)


class ResultManager:
    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Union[Prize, str]) -> Winner:
        winner = Winner(
            user=user,
            prize=prize,
            winning_order=len(self._winners) + 1,
            won_at=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        """Return all winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Union[Prize, str]]) -> dict[str, list[Winner]]:
        names = [_prize_name(prize) for prize in prizes]
        result: dict[str, list[Winner]] = {name: [] for name in names}
        for winner in self._winners:
            if winner.prize_name in result:
                result[winner.prize_name].append(winner)
        return result

    def export_to_csv(self, prizes: list[Union[Prize, str]]) -> tuple[bool, str]:
        """Export the complete winner list to awards_result_YYYYMMDD.txt (CSV format)."""
        path = os.path.join(os.getcwd(), f"awards_result_{datetime.now():%Y%m%d}.txt")
        order = {}
        for index, prize in enumerate(prizes):
            order.setdefault(_prize_name(prize), index)
        fallback_index = len(order)
        ordered = sorted(
            self._winners,
            key=lambda w: (order.get(w.prize_name, fallback_index), w.winning_order),
        )
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize"])
                for winner in ordered:
                    writer.writerow([winner.user.name, winner.user.department, winner.prize_name])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
