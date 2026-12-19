"""Winner recording, grouping and CSV export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import date

from lottery_system.models import Prize, User


@dataclass(frozen=True)
class Winner:
    """A winning record."""

    user: User
    prize_name: str


class ResultManager:
    """Keeps the winner list in real time and prevents repeat winners."""

    def __init__(self):
        self._winners: list[Winner] = []
        self._winner_keys: set[str] = set()

    @staticmethod
    def _key(user: User) -> str:
        return user.name.strip().casefold()

    def has_won(self, user: User) -> bool:
        return self._key(user) in self._winner_keys

    def add_winner(self, user: User, prize) -> None:
        if self.has_won(user):
            raise ValueError(f"{user.name} has already won a prize.")
        prize_name = prize.name if isinstance(prize, Prize) else str(prize)
        self._winners.append(Winner(user, prize_name))
        self._winner_keys.add(self._key(user))

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict:
        """Map prize name -> winners, ordered by the given prize sequence."""
        grouped: dict[str, list[Winner]] = {}
        for prize in prizes:
            grouped.setdefault(prize.name, [])
        for winner in self._winners:
            grouped.setdefault(winner.prize_name, []).append(winner)
        return grouped

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        """Export the complete winner list to current_dir/awards_result_YYYYMMDD.txt as CSV.

        Format: header "Name,Department,Prize Name", then one row per winner,
        grouped by prize in the given prize order. Plain UTF-8 without BOM.
        """
        filename = f"awards_result_{date.today().strftime('%Y%m%d')}.txt"
        path = os.path.join(os.getcwd(), filename)
        grouped = self.get_winners_by_prize(prizes)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name"])
                for prize_name, winners in grouped.items():
                    for winner in winners:
                        writer.writerow(
                            [winner.user.name, winner.user.department, prize_name]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
