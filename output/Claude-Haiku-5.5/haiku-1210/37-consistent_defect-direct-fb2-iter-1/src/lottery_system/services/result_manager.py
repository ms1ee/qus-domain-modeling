"""Winner recording, grouped summaries and CSV-style export."""

from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User

_LEVEL_WORDS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5}
_LEVEL_RE = re.compile(r"\b(first|second|third|fourth|fifth)\b", re.IGNORECASE)


def prize_level(name: str) -> int:
    """Return the prize level (1 = highest). Unknown levels sort last."""
    match = _LEVEL_RE.search(name)
    if match:
        return _LEVEL_WORDS[match.group(1).lower()]
    return 999


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize_name: str
    order: int
    winning_time: str


class ResultManager:
    """Keeps the winner list and produces summaries and exports."""

    HEADER = ["Name", "Department", "Prize Name", "Winning Time"]

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> None:
        """Record a winner for the given prize."""
        prize_name = getattr(prize, "name", prize)
        self._winners.append(
            Winner(
                user=user,
                prize_name=str(prize_name),
                order=len(self._winners) + 1,
                winning_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            )
        )

    def _winners_for(self, prize_name: str) -> list[Winner]:
        return [w for w in self._winners if w.prize_name == prize_name]

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Map prize name -> winners, ordered by prize level (high to low).

        Winners within the same prize are in winning time order.
        """
        ordered = sorted(prizes, key=lambda p: prize_level(p.name))
        result: dict[str, list[Winner]] = {}
        for prize in ordered:
            result[prize.name] = self._winners_for(prize.name)
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list to <cwd>/awards_result_YYYYMMDD.txt in CSV format."""
        grouped = self.get_winners_by_prize(prizes)
        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow(self.HEADER)
                for winners in grouped.values():
                    for winner in winners:
                        writer.writerow([
                            winner.user.name,
                            winner.user.department,
                            winner.prize_name,
                            winner.winning_time,
                        ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
