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


class ResultManager:
    """Maintains the winner list in real time and exports it."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []
        self._winner_names: set[str] = set()

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner. Raises ValueError if the person already won."""
        if user.name in self._winner_names:
            raise ValueError(f"{user.name} has already won a prize.")
        winner = Winner(user=user, prize=prize, draw_order=len(self._winners) + 1)
        self._winners.append(winner)
        self._winner_names.add(user.name)
        return winner

    def has_won(self, user: User) -> bool:
        """Return True if the user has already won."""
        return user.name in self._winner_names

    def get_winner_names(self) -> set[str]:
        """Return a copy of the set of winner names."""
        return set(self._winner_names)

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
        """Export the winner list to current_dir/awards_result_YYYYMMDD.txt as CSV."""
        filename = f"awards_result_{date.today().strftime('%Y%m%d')}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            grouped = self.get_winners_by_prize(prizes)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Prize", "Name", "Department", "Draw Order"])
                for prize_name, winners in grouped.items():
                    for winner in winners:
                        writer.writerow(
                            [
                                prize_name,
                                winner.user.name,
                                winner.user.department,
                                winner.draw_order,
                            ]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Result successfully exported to {path}"
