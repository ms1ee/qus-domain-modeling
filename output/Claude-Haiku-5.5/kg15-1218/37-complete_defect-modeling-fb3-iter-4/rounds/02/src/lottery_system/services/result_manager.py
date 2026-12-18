"""Winner bookkeeping, grouping and CSV-style export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import date

from lottery_system.models import Prize, User


@dataclass
class Winner:
    """A winning record: who won which prize, and in which draw order."""

    user: User
    prize: Prize
    draw_order: int


def _key(value: str) -> str:
    """Normalise names for comparison (case-insensitive, whitespace-trimmed)."""
    return " ".join((value or "").split()).casefold()


class ResultManager:
    """Maintains the winner list in real time and exports it."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []
        self._winner_keys: set[str] = set()

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner. Raises ValueError if the person already won."""
        key = _key(user.name)
        if key in self._winner_keys:
            raise ValueError(f"{user.name} has already won a prize.")
        winner = Winner(user=user, prize=prize, draw_order=len(self._winners) + 1)
        self._winners.append(winner)
        self._winner_keys.add(key)
        return winner

    def has_won(self, user: User) -> bool:
        """Return True if the user has already won."""
        return _key(user.name) in self._winner_keys

    def get_winner_names(self) -> set[str]:
        """Return a copy of the set of normalised winner names."""
        return set(self._winner_keys)

    def get_all_winners(self) -> list[Winner]:
        """Return all winners in draw order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name, following the given prize order."""
        grouped: dict[str, list[Winner]] = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            grouped.setdefault(winner.prize.name, []).append(winner)
        return grouped

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the complete winner list (in winning order) to
        current_dir/awards_result_YYYYMMDD.txt as CSV.

        Columns: Name, Department, Prize Name.
        """
        filename = f"awards_result_{date.today().strftime('%Y%m%d')}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name"])
                for winner in self._winners:
                    writer.writerow(
                        [winner.user.name, winner.user.department, winner.prize.name]
                    )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Result successfully exported to {path}"
