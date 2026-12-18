"""Winner recording, ordered summaries and CSV export."""
from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User

_LEVEL_WORDS = {
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
    "sixth": 6,
    "seventh": 7,
    "eighth": 8,
    "ninth": 9,
    "tenth": 10,
}
_LEVEL_PATTERN = re.compile(r"\b(" + "|".join(_LEVEL_WORDS) + r")\s+prize\b", re.IGNORECASE)


@dataclass(frozen=True)
class Winner:
    """A winning record."""

    user: User
    prize_name: str
    winning_order: int
    winning_time: datetime


class ResultManager:
    """Stores winners and produces ordered summaries and exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner for a prize and return the Winner record."""
        order = sum(1 for winner in self._winners if winner.prize_name == prize.name) + 1
        winner = Winner(
            user=user,
            prize_name=prize.name,
            winning_order=order,
            winning_time=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        """Return all winners in the order they were drawn."""
        return list(self._winners)

    @staticmethod
    def _level(prize: Prize, position: int) -> int:
        """Prize level: lower number = higher prize. Derived from the name
        ("First Prize", "Second Prize", ...). Unranked prizes follow ranked ones
        and keep their configured sequence."""
        match = _LEVEL_PATTERN.search(prize.name)
        if match:
            return _LEVEL_WORDS[match.group(1).lower()]
        return 100 + position

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Return winners grouped by prize name, ordered by prize level (high to low),
        with winners inside each prize ordered by winning order."""
        indexed = sorted(
            enumerate(prizes),
            key=lambda item: (self._level(item[1], item[0]), item[0]),
        )
        result: dict[str, list[Winner]] = {}
        for _, prize in indexed:
            winners = [winner for winner in self._winners if winner.prize_name == prize.name]
            result[prize.name] = sorted(winners, key=lambda winner: winner.winning_order)
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the complete winner list to <cwd>/awards_result_YYYYMMDD.txt in CSV format."""
        date_text = datetime.now().strftime("%Y%m%d")
        path = os.path.join(os.getcwd(), f"awards_result_{date_text}.txt")
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for winners in self.get_winners_by_prize(prizes).values():
                    for winner in winners:
                        writer.writerow([
                            winner.user.name,
                            winner.user.department,
                            winner.prize_name,
                            winner.winning_time.strftime("%Y-%m-%d %H:%M:%S"),
                        ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
