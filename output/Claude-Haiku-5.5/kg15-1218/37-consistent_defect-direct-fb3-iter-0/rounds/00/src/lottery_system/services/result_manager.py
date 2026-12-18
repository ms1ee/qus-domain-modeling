"""Winner recording, summary grouping and CSV/TXT export."""

from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User

_LEVEL_PATTERN = re.compile(r"\b(first|second|third)\b", re.IGNORECASE)
_LEVEL_VALUES = {"first": 1, "second": 2, "third": 3}
_UNKNOWN_LEVEL = 99


def prize_level(prize_name: str) -> int:
    """Return the level of a prize (1 = highest). Unknown levels sort last."""
    match = _LEVEL_PATTERN.search(prize_name or "")
    if match is None:
        return _UNKNOWN_LEVEL
    return _LEVEL_VALUES[match.group(1).lower()]


@dataclass(frozen=True)
class Winner:
    """A single winning record."""

    user: User
    prize_name: str
    sequence: int
    won_at: datetime


class ResultManager:
    """Keeps the winner list in winning order and exports it."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def has_won(self, name: str) -> bool:
        return any(winner.user.name == name for winner in self._winners)

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner. A person can win only once."""
        if self.has_won(user.name):
            raise ValueError(f"{user.name} has already won a prize.")
        winner = Winner(
            user=user,
            prize_name=prize.name,
            sequence=len(self._winners) + 1,
            won_at=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize, ordered from highest level to lowest.

        Within the same prize, winners are in winning time order.
        """
        ordered_prizes = sorted(prizes, key=lambda prize: prize_level(prize.name))
        grouped: dict[str, list[Winner]] = {}
        for prize in ordered_prizes:
            grouped[prize.name] = [
                winner for winner in self._winners if winner.prize_name == prize.name
            ]
        return grouped

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list to <cwd>/awards_result_YYYYMMDD.txt as CSV."""
        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        grouped = self.get_winners_by_prize(prizes)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for winners in grouped.values():
                    for winner in winners:
                        writer.writerow(
                            [
                                winner.user.name,
                                winner.user.department,
                                winner.prize_name,
                                winner.won_at.strftime("%Y-%m-%d %H:%M:%S"),
                            ]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
