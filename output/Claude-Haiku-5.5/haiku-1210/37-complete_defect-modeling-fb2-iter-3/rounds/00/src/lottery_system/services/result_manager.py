"""Winner recording, grouping and CSV export."""
from __future__ import annotations

import csv
import os
from dataclasses import dataclass, field
from datetime import datetime

from lottery_system.models import Prize, User


@dataclass(frozen=True)
class Winner:
    """A single winning record."""

    user: User
    prize_name: str
    order: int
    won_at: datetime = field(default_factory=datetime.now)


class ResultManager:
    """Keeps the winner list in real time and exports it."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []
        self._winner_names: set[str] = set()

    def has_won(self, user: User) -> bool:
        return user.name in self._winner_names

    def add_winner(self, user: User, prize: Prize) -> Winner:
        if self.has_won(user):
            raise ValueError(f"{user.name} has already won a prize")
        winner = Winner(user=user, prize_name=prize.name, order=len(self._winners) + 1)
        self._winners.append(winner)
        self._winner_names.add(user.name)
        return winner

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        grouped: dict[str, list[Winner]] = {}
        for prize in prizes:
            grouped[prize.name] = [w for w in self._winners if w.prize_name == prize.name]
        return grouped

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        grouped = self.get_winners_by_prize(prizes)
        rows = [winner for prize in prizes for winner in grouped.get(prize.name, [])]
        if not rows:
            return False, "No winners to export."

        stamp = datetime.now().strftime("%Y%m%d")
        path = os.path.join(os.getcwd(), f"awards_result_{stamp}.txt")
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Winning Order", "Name", "Department", "Prize"])
                for winner in rows:
                    writer.writerow(
                        [winner.order, winner.user.name, winner.user.department, winner.prize_name]
                    )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
