"""Winner recording, ordering and CSV export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import User

_LEVEL_KEYWORDS = (
    ("special", 0),
    ("grand", 0),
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
)


@dataclass(frozen=True)
class Winner:
    user: User
    prize_name: str
    sequence: int
    timestamp: str


def _prize_name(prize) -> str:
    return getattr(prize, "name", None) or str(prize)


def _level_rank(name: str) -> int:
    lower = name.casefold()
    for keyword, rank in _LEVEL_KEYWORDS:
        if keyword in lower:
            return rank
    return 999


class ResultManager:
    """Keeps the complete winner history."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []
        self._counter = 0

    def add_winner(self, user: User, prize) -> Winner:
        self._counter += 1
        winner = Winner(
            user=user,
            prize_name=_prize_name(prize),
            sequence=self._counter,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        self._winners.append(winner)
        return winner

    def get_winners_by_prize(self, prizes) -> dict[str, list[Winner]]:
        """Keys ordered by prize level (high to low), stable by configured order.
        Winners within a prize are ordered by winning time."""
        indexed = list(enumerate(prizes))
        indexed.sort(key=lambda ip: (_level_rank(_prize_name(ip[1])), ip[0]))
        result: dict[str, list[Winner]] = {}
        for _, prize in indexed:
            name = _prize_name(prize)
            if name in result:
                continue
            matches = [w for w in self._winners if w.prize_name == name]
            result[name] = sorted(matches, key=lambda w: w.sequence)
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        grouped = self.get_winners_by_prize(prizes)
        filename = f"awards_result_{datetime.now().strftime('%Y%m%d')}.txt"
        path = os.path.join(os.getcwd(), filename)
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
                            winner.timestamp,
                        ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
