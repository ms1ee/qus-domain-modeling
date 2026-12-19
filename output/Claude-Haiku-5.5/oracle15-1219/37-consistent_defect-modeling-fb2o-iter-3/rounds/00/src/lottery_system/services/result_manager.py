"""Winner recording, grouping and CSV-style export."""

from __future__ import annotations

import csv
import os
from datetime import datetime

from lottery_system.models import Prize, User


class Winner:
    """A single winning record."""

    def __init__(self, user: User, prize: Prize, winning_order: int = 0, winning_time: datetime | None = None):
        self.user = user
        self.prize = prize
        self.winning_order = winning_order
        self.winning_time = winning_time or datetime.now()

    def __repr__(self) -> str:
        return f"Winner(user={self.user!r}, prize={self.prize.name!r}, order={self.winning_order})"


class ResultManager:
    """Maintains the complete winner list in real time."""

    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner in winning order."""
        winner = Winner(user, prize, len(self._winners) + 1, datetime.now())
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        """Return all winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name; each list is in winning order."""
        result: dict[str, list[Winner]] = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            if winner.prize.name in result:
                result[winner.prize.name].append(winner)
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list to awards_result_YYYYMMDD.txt in the current directory."""
        ordered = sorted(prizes, key=lambda p: p.level)
        grouped = self.get_winners_by_prize(ordered)
        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for prize in ordered:
                    for winner in grouped.get(prize.name, []):
                        writer.writerow([
                            winner.user.name,
                            winner.user.department,
                            prize.name,
                            winner.winning_time.strftime("%Y-%m-%d %H:%M:%S"),
                        ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Results successfully exported to {path}"
