"""Winner tracking, grouping and CSV-style export."""
from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User, normalize


@dataclass(frozen=True)
class Winner:
    user: User
    prize_name: str


class ResultManager:
    """Keeps the winner list in real time and prevents duplicate winners."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []
        self._winner_keys: set[str] = set()

    def is_winner(self, user: User) -> bool:
        return normalize(user.name) in self._winner_keys

    def add_winner(self, user: User, prize: Prize) -> Winner:
        key = normalize(user.name)
        if key in self._winner_keys:
            raise ValueError(f"{user.name} has already won a prize.")
        winner = Winner(user=user, prize_name=prize.name)
        self._winners.append(winner)
        self._winner_keys.add(key)
        return winner

    def winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        grouped: dict[str, list[Winner]] = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            if winner.prize_name in grouped:
                grouped[winner.prize_name].append(winner)
        return grouped

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        grouped = self.get_winners_by_prize(prizes)
        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize"])
                for prize in prizes:
                    for winner in grouped[prize.name]:
                        writer.writerow(
                            [winner.user.name, winner.user.department, winner.prize_name]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
