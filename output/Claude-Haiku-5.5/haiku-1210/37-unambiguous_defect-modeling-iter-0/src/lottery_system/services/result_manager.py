"""Winner tracking, ranking, display helpers and CSV export."""

from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass, field
from datetime import datetime

from lottery_system.models import Prize, User


_ORDINAL_LEVELS = {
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
_LEVEL_PATTERN = re.compile(
    r"^\s*(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\s+prize\b",
    re.IGNORECASE,
)


def prize_level(prize_name: str) -> int | None:
    """Derive the prize level from its name (e.g. 'First Prize - ...' -> 1).
    Returns None when the name carries no recognized level."""
    match = _LEVEL_PATTERN.match(prize_name)
    if not match:
        return None
    return _ORDINAL_LEVELS[match.group(1).lower()]


@dataclass
class Winner:
    """A single winning record."""

    user: User
    prize_name: str = ""
    winning_order: int = 0
    drawn_at: datetime = field(default_factory=datetime.now)


class ResultManager:
    """Stores winners and produces ranked lists and exports."""

    CSV_HEADER = [
        "Prize Level",
        "Prize Name",
        "Winning Order",
        "Name",
        "Department",
        "Drawn At",
    ]

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner for the prize, in winning time order."""
        winner = Winner(
            user=user,
            prize_name=prize.name,
            winning_order=len(self._winners) + 1,
            drawn_at=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Map each prize name to its winners in winning time order."""
        return {
            prize.name: [w for w in self._winners if w.prize_name == prize.name]
            for prize in prizes
        }

    def get_ranked_prizes(self, prizes: list[Prize]) -> list[Prize]:
        """Prizes ordered from highest level (First) to lowest; unknown levels
        follow in their configured order."""

        def sort_key(item: tuple[int, Prize]) -> tuple[int, int, int]:
            index, prize = item
            level = prize_level(prize.name)
            if level is not None:
                return (0, level, index)
            return (1, 0, index)

        return [prize for _, prize in sorted(enumerate(prizes), key=sort_key)]

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the ranked winner list to awards_result_YYYYMMDD.txt in CSV format."""
        rows: list[list[object]] = []
        for prize in self.get_ranked_prizes(prizes):
            level = prize_level(prize.name)
            for winner in self.get_winners_by_prize([prize])[prize.name]:
                rows.append(
                    [
                        level if level is not None else "",
                        prize.name,
                        winner.winning_order,
                        winner.user.name,
                        winner.user.department,
                        winner.drawn_at.strftime("%Y-%m-%d %H:%M:%S"),
                    ]
                )

        if not rows:
            return False, "No winners to export."

        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(self.CSV_HEADER)
                writer.writerows(rows)
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
