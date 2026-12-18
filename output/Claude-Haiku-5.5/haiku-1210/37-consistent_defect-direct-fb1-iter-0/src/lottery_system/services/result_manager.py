"""Winner recording, summarizing and CSV/txt export."""

from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


_LEVEL_WORDS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5}
_UNKNOWN_LEVEL = 99


def prize_level(prize_name: str) -> int:
    """Return the level rank of a prize (1 = highest). Unknown levels sort last."""
    lowered = prize_name.casefold()
    for word, rank in _LEVEL_WORDS.items():
        if re.search(rf"\b{word}\b", lowered):
            return rank
    return _UNKNOWN_LEVEL


@dataclass(frozen=True)
class Winner:
    """A single winning record."""

    user: User
    prize_name: str
    order: int
    timestamp: datetime


class ResultManager:
    """Keeps the complete winner list for the event."""

    HEADER = ["Name", "Department", "Prize Name", "Winning Time"]

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize | str) -> Winner:
        """Record a winner for a prize."""
        prize_name = prize.name if isinstance(prize, Prize) else str(prize)
        winner = Winner(
            user=user,
            prize_name=prize_name,
            order=len(self._winners) + 1,
            timestamp=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name, preserving winning order within each prize."""
        grouped: dict[str, list[Winner]] = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            grouped.setdefault(winner.prize_name, []).append(winner)
        return grouped

    def get_summary(self, prizes: list[Prize]) -> list[Winner]:
        """Return all winners sorted by prize level (high to low), then winning order."""
        rank = {prize.name: index for index, prize in enumerate(prizes)}
        return sorted(
            self._winners,
            key=lambda w: (
                prize_level(w.prize_name),
                rank.get(w.prize_name, len(rank)),
                w.order,
            ),
        )

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list to current_dir/awards_result_YYYYMMDD.txt in CSV format."""
        try:
            ordered = self.get_summary(prizes)
            filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
            path = os.path.join(os.getcwd(), filename)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(self.HEADER)
                for winner in ordered:
                    writer.writerow([
                        winner.user.name,
                        winner.user.department,
                        winner.prize_name,
                        winner.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                    ])
            return True, f"Winner list successfully exported to {path}"
        except OSError as exc:
            return False, f"Export failed: {exc}"
