"""Winner recording, ordering, and CSV export."""

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import User

_LEVEL_WORDS = {"first": 5, "second": 4, "third": 3, "fourth": 2, "fifth": 1}


def prize_level(prize_name: str) -> int:
    """Derive a prize level from ordinal words in its name (higher is better)."""
    for word in re.findall(r"[a-z]+", prize_name.lower()):
        if word in _LEVEL_WORDS:
            return _LEVEL_WORDS[word]
    return 0


@dataclass
class Winner:
    """A single winning record."""

    user: User
    prize_name: str = ""
    order: int = 0


class ResultManager:
    """Keeps all winners in winning order and produces summaries."""

    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize) -> Winner:
        """Record a winner for the given prize."""
        winner = Winner(user=user, prize_name=prize.name, order=len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    def get_winners_by_prize(self, prizes) -> dict:
        """Return winners grouped by prize name, ordered from highest to lowest level.

        Within a prize, winners are in winning order.
        """
        ordered = sorted(prizes, key=lambda prize: -prize_level(prize.name))
        grouped: dict[str, list[Winner]] = {}
        for prize in ordered:
            grouped[prize.name] = [w for w in self._winners if w.prize_name == prize.name]
        return grouped

    def _ordered_prize_names(self, prizes) -> list[str]:
        """Prize names from highest to lowest level, including prizes that only appear in winners."""
        names: list[str] = []
        for prize in prizes:
            if prize.name not in names:
                names.append(prize.name)
        for winner in self._winners:
            if winner.prize_name not in names:
                names.append(winner.prize_name)
        return sorted(names, key=lambda name: -prize_level(name))

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        """Export the complete winner list to current_dir/awards_result_YYYYMMDD.txt as CSV.

        Columns: Name, Department, Prize Name. Rows use '\\n' line endings.
        Every recorded winner is exported, in prize level order then winning order.
        """
        filename = f"awards_result_{datetime.now().strftime('%Y%m%d')}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(["Name", "Department", "Prize Name"])
                for prize_name in self._ordered_prize_names(prizes):
                    for winner in self._winners:
                        if winner.prize_name == prize_name:
                            writer.writerow(
                                [winner.user.name, winner.user.department, prize_name]
                            )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
