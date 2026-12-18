"""Winner recording, ordering and CSV export."""

from __future__ import annotations

import csv
import datetime
import os
import re
from dataclasses import dataclass

from lottery_system.models import Prize, User


_LEVEL_KEYWORDS = (("first", 1), ("second", 2), ("third", 3))


def _prize_level(name: str) -> int:
    lowered = name.lower()
    for keyword, level in _LEVEL_KEYWORDS:
        if re.search(rf"\b{keyword}\b", lowered):
            return level
    return 99


@dataclass(frozen=True)
class Winner:
    """A single winning record."""

    user: User
    prize_name: str
    sequence: int
    winning_time: datetime.datetime


class ResultManager:
    """Keeps the complete winner list for the current lottery."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []
        self._sequence = 0

    def add_winner(self, user: User, prize: Prize) -> Winner:
        prize_name = getattr(prize, "name", prize)
        self._sequence += 1
        winner = Winner(
            user=user,
            prize_name=str(prize_name),
            sequence=self._sequence,
            winning_time=datetime.datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize, ordered by prize level (high to low), then by winning order."""
        ordered = sorted(
            enumerate(prizes),
            key=lambda item: (_prize_level(item[1].name), item[0]),
        )
        result: dict[str, list[Winner]] = {}
        for _, prize in ordered:
            result.setdefault(prize.name, [])
        for winner in sorted(self._winners, key=lambda w: w.sequence):
            if winner.prize_name in result:
                result[winner.prize_name].append(winner)
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list to <cwd>/awards_result_YYYYMMDD.txt in CSV format."""
        date_text = datetime.date.today().strftime("%Y%m%d")
        path = os.path.join(os.getcwd(), f"awards_result_{date_text}.txt")
        grouped = self.get_winners_by_prize(prizes)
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
        return True, f"Winner list successfully exported to {path}"
