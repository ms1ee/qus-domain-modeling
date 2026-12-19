"""Winner recording, summarizing and CSV export."""
from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User

_LEVEL_KEYWORDS = {
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
}


def prize_level(prize) -> int:
    """Return the rank of a prize (1 = highest). Unknown levels rank last."""
    name = prize.name if isinstance(prize, Prize) else str(prize)
    lowered = name.strip().lower()
    for keyword, level in _LEVEL_KEYWORDS.items():
        if lowered.startswith(keyword):
            return level
    return 999


@dataclass
class Winner:
    user: User
    prize_name: str
    won_at: datetime
    sequence: int


class ResultManager:
    """Stores winners in winning order and produces summaries."""

    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(
            user=user,
            prize_name=prize.name,
            won_at=datetime.now(),
            sequence=len(self._winners) + 1,
        )
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict:
        """Map prize name -> winners, ordered by prize level (high to low),
        then by winning time within each prize."""
        ordered = sorted(prizes, key=prize_level)  # stable sort
        result: dict[str, list[Winner]] = {}
        for prize in ordered:
            name = prize.name if isinstance(prize, Prize) else str(prize)
            result[name] = [w for w in self._winners if w.prize_name == name]
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        """Export the complete winner list to current_dir/awards_result_YYYYMMDD.txt."""
        grouped = self.get_winners_by_prize(prizes)
        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for winners in grouped.values():
                    for winner in winners:
                        writer.writerow([
                            winner.user.name,
                            winner.user.department,
                            winner.prize_name,
                            winner.won_at.strftime("%Y-%m-%d %H:%M:%S"),
                        ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
