"""Winner bookkeeping, grouping and CSV-style export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import date
from typing import Any

from lottery_system.models import Prize, User


@dataclass
class Winner:
    """A winning record: who won which prize, and in which draw order."""

    user: User
    prize: Prize
    draw_order: int


def _key(value: str) -> str:
    """Normalise names for comparison (case-insensitive, whitespace-trimmed)."""
    return " ".join(str(value or "").split()).casefold()


def _user_name(user: Any) -> str:
    """Return the person's name whether the user is a User object or a plain string."""
    return str(getattr(user, "name", user) or "")


def _user_department(user: Any) -> str:
    """Return the person's department, or an empty string if unknown."""
    return str(getattr(user, "department", "") or "")


def _prize_name(prize: Any) -> str:
    """Return the prize name whether the prize is a Prize object or a plain string."""
    return str(getattr(prize, "name", prize) or "")


class ResultManager:
    """Maintains the winner list in real time and exports it."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []
        self._winner_keys: set[str] = set()

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner. Raises ValueError if the person already won."""
        key = _key(_user_name(user))
        if key in self._winner_keys:
            raise ValueError(f"{_user_name(user)} has already won a prize.")
        winner = Winner(user=user, prize=prize, draw_order=len(self._winners) + 1)
        self._winners.append(winner)
        self._winner_keys.add(key)
        return winner

    def has_won(self, user: User) -> bool:
        """Return True if the user has already won."""
        return _key(_user_name(user)) in self._winner_keys

    def get_winner_names(self) -> set[str]:
        """Return a copy of the set of normalised winner names."""
        return set(self._winner_keys)

    def get_all_winners(self) -> list[Winner]:
        """Return all winners in draw order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name, following the given prize order."""
        grouped: dict[str, list[Winner]] = {_prize_name(prize): [] for prize in prizes}
        for winner in self._winners:
            grouped.setdefault(_prize_name(winner.prize), []).append(winner)
        return grouped

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list to current_dir/awards_result_YYYYMMDD.txt as CSV.

        Winners are grouped in the given prize order. Each row: name, department,
        prize name, preceded by a header row.
        """
        filename = f"awards_result_{date.today().strftime('%Y%m%d')}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            grouped = self.get_winners_by_prize(prizes)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(["Name", "Department", "Prize Name"])
                for prize_name, winners in grouped.items():
                    for winner in winners:
                        writer.writerow(
                            [
                                _user_name(winner.user),
                                _user_department(winner.user),
                                prize_name,
                            ]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Result successfully exported to {path}"
