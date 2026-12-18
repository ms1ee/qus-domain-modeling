"""Winner recording, ordering, display grouping and CSV export."""

from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User

_LEVEL_WORDS = {
    "grand": 0,
    "special": 0,
    "first": 1,
    "1st": 1,
    "second": 2,
    "2nd": 2,
    "third": 3,
    "3rd": 3,
    "fourth": 4,
    "4th": 4,
    "fifth": 5,
    "5th": 5,
}
_UNRANKED = 1000


@dataclass(frozen=True)
class Winner:
    """A single winning record."""

    user: User
    prize_name: str
    order: int
    won_at: datetime


def level_rank(prize_name: str) -> int:
    """Return a numeric level for a prize name; lower means higher prize level."""
    for token in re.findall(r"[a-z0-9]+", prize_name.casefold()):
        if token in _LEVEL_WORDS:
            return _LEVEL_WORDS[token]
    return _UNRANKED


def sort_prizes_by_level(prizes) -> list[Prize]:
    """Sort prizes from high to low level; ties keep their configured order."""
    return sorted(prizes, key=lambda p: level_rank(p.name))


class ResultManager:
    """Stores all winners in winning order."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner for a prize."""
        winner = Winner(
            user=user,
            prize_name=prize.name,
            order=len(self._winners) + 1,
            won_at=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        """Return all winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict[str, list[Winner]]:
        """Group winners by prize name, ordered by prize level (high to low).

        Within each prize, winners are in winning time order.
        """
        result: dict[str, list[Winner]] = {}
        for prize in sort_prizes_by_level(prizes):
            result.setdefault(prize.name, [])
        for winner in self._winners:
            result.setdefault(winner.prize_name, []).append(winner)
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        """Export the winner list to awards_result_YYYYMMDD.txt in the current directory."""
        grouped = self.get_winners_by_prize(prizes)
        rows = [w for winners in grouped.values() for w in winners]
        if not rows:
            return False, "No winners to export."

        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for winner in rows:
                    writer.writerow([
                        winner.user.name,
                        winner.user.department,
                        winner.prize_name,
                        winner.won_at.strftime("%Y-%m-%d %H:%M:%S"),
                    ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
