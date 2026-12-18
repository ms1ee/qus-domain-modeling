"""Winner recording, grouping and CSV export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass, field
from datetime import datetime

from ..models import Prize, User, sort_prizes_by_level


@dataclass
class Winner:
    """A winning record. Only `user` is required; other fields have defaults."""

    user: User
    prize_name: str = ""
    winning_order: int = 0
    winning_time: datetime = field(default_factory=datetime.now)


class ResultManager:
    """Keeps the winner list and exports it."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner; the winning order is assigned automatically."""
        winner = Winner(
            user=user,
            prize_name=prize.name,
            winning_order=len(self._winners) + 1,
            winning_time=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Return winners grouped by prize name, in the order of the given prizes."""
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            result[prize.name] = [w for w in self._winners if w.prize_name == prize.name]
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list to awards_result_YYYYMMDD.txt in the current directory."""
        ordered = sort_prizes_by_level(prizes)
        winners_map = self.get_winners_by_prize(ordered)
        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", encoding="utf-8", newline="") as file:
                writer = csv.writer(file)
                writer.writerow(
                    ["Prize Level", "Prize Name", "Winning Order", "Name", "Department", "Winning Time"]
                )
                for prize in ordered:
                    level = prize.level_rank()
                    level_text = str(level) if level < 99 else "Custom"
                    for winner in winners_map.get(prize.name, []):
                        writer.writerow(
                            [
                                level_text,
                                winner.prize_name,
                                winner.winning_order,
                                winner.user.name,
                                winner.user.department,
                                winner.winning_time.strftime("%Y-%m-%d %H:%M:%S"),
                            ]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
