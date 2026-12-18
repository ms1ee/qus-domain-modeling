"""Winner recording, ordering and CSV export."""
from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime
from typing import Union

from lottery_system.models import Prize, User

_LEVEL_WORDS = [
    ("special", 0),
    ("first", 1),
    ("second", 2),
    ("third", 3),
    ("fourth", 4),
    ("fifth", 5),
    ("sixth", 6),
    ("seventh", 7),
    ("eighth", 8),
    ("ninth", 9),
    ("tenth", 10),
]


def _level_rank(prize_name: str) -> int:
    lowered = prize_name.lower()
    for word, rank in _LEVEL_WORDS:
        if word in lowered:
            return rank
    return 99


def _prize_name(prize: Union[Prize, str]) -> str:
    if isinstance(prize, str):
        return prize
    return prize.name


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize_name: str = ""
    order: int = 0

    @property
    def prize(self) -> str:
        return self.prize_name


class ResultManager:
    """Stores winners in winning order and produces summaries and exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Union[Prize, str]) -> Winner:
        winner = Winner(
            user=user,
            prize_name=_prize_name(prize),
            order=len(self._winners) + 1,
        )
        self._winners.append(winner)
        return winner

    def get_winners_by_prize(self, prizes: list) -> dict[str, list[Winner]]:
        """Group winners by prize, ordered by prize level (high to low),
        then by winning time within each prize."""
        names = [_prize_name(p) for p in prizes]
        indexed = sorted(
            enumerate(names),
            key=lambda item: (_level_rank(item[1]), item[0]),
        )
        result: dict[str, list[Winner]] = {}
        for _, name in indexed:
            if name in result:
                continue
            result[name] = [w for w in self._winners if w.prize_name == name]
        return result

    def export_to_csv(self, prizes: list) -> tuple[bool, str]:
        """Export the complete winner list to ./awards_result_YYYYMMDD.txt in CSV format."""
        date_str = datetime.now().strftime("%Y%m%d")
        path = os.path.join(os.getcwd(), f"awards_result_{date_str}.txt")
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Prize Name", "Name", "Department", "Winning Order"])
                for prize_name, winners in self.get_winners_by_prize(prizes).items():
                    for winner in winners:
                        writer.writerow(
                            [prize_name, winner.user.name, winner.user.department, winner.order]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
