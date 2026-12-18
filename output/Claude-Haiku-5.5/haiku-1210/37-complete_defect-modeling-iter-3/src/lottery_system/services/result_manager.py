"""Winner recording, grouping and CSV-style export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import User


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize_name: str
    winning_order: int

    @property
    def name(self) -> str:
        return self.user.name

    @property
    def department(self) -> str:
        return self.user.department


class ResultManager:
    """Keeps the winner list and exports it."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize) -> Winner:
        """Record a winner for a prize (``prize`` is a Prize or a prize name)."""
        prize_name = getattr(prize, "name", prize)
        winner = Winner(user=user, prize_name=str(prize_name), winning_order=len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        """Return all winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict[str, list[Winner]]:
        """Group winners by prize name, keeping the given prize order."""
        grouped: dict[str, list[Winner]] = {}
        for prize in prizes:
            name = getattr(prize, "name", prize)
            grouped[name] = [w for w in self._winners if w.prize_name == name]
        return grouped

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        """Export the winner list to current_dir/awards_result_YYYYMMDD.txt in CSV format."""
        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)

        ordered: list[Winner] = []
        for winners in self.get_winners_by_prize(prizes).values():
            ordered.extend(winners)
        known = {getattr(p, "name", p) for p in prizes}
        ordered.extend(w for w in self._winners if w.prize_name not in known)

        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize"])
                for winner in ordered:
                    writer.writerow([winner.name, winner.department, winner.prize_name])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
