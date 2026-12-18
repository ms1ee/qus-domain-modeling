"""Winner tracking, grouping and CSV-style export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


@dataclass(frozen=True)
class Winner:
    """A winning record."""

    user: User
    prize_name: str


class ResultManager:
    """Keeps the complete winner list and exports it."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> None:
        """Record a winner. The same person cannot win twice."""
        if any(winner.user.name == user.name for winner in self._winners):
            raise ValueError(f"{user.name} has already won a prize.")
        self._winners.append(Winner(user=user, prize_name=prize.name))

    def get_winners(self) -> list[Winner]:
        """All winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name, keeping the order of the given prizes."""
        grouped: dict[str, list[Winner]] = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            grouped.setdefault(winner.prize_name, []).append(winner)
        return grouped

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the complete winner list to ./awards_result_YYYYMMDD.txt in CSV format.

        Winners are written in prize order first; any winner whose prize is not in
        `prizes` is appended afterwards in winning order so nothing is lost.
        """
        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)

        ordered: list[Winner] = []
        grouped = self.get_winners_by_prize(prizes)
        for prize in prizes:
            ordered.extend(grouped.get(prize.name, []))
        known_names = {prize.name for prize in prizes}
        ordered.extend(w for w in self._winners if w.prize_name not in known_names)

        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize"])
                for winner in ordered:
                    writer.writerow([winner.user.name, winner.user.department, winner.prize_name])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
