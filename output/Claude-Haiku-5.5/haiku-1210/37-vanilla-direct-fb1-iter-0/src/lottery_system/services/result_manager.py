"""Winner tracking, result grouping and CSV export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass, field
from datetime import datetime

from lottery_system.models import Prize, User

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
_LEVEL_KEYWORDS = (
    ("grand", 0),
    ("special", 0),
    ("first", 1),
    ("second", 2),
    ("third", 3),
)


def prize_level(prize_name: str) -> int:
    """Return a numeric level (lower = higher prize). Unknown levels sort last."""
    lowered = prize_name.casefold()
    for keyword, rank in _LEVEL_KEYWORDS:
        if keyword in lowered:
            return rank
    return 99


@dataclass
class Winner:
    """A single winning record."""

    user: User
    prize: Prize
    won_at: datetime = field(default_factory=datetime.now)

    @property
    def prize_name(self) -> str:
        return self.prize.name


class ResultManager:
    """Keeps the real-time winner list and produces summaries and exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    @property
    def winners(self) -> list[Winner]:
        return list(self._winners)

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(user=user, prize=prize)
        self._winners.append(winner)
        return winner

    def winner_names(self) -> set[str]:
        return {w.user.name for w in self._winners}

    def is_winner(self, name: str) -> bool:
        return name in self.winner_names()

    @staticmethod
    def sort_prizes_by_level(prizes) -> list[Prize]:
        # sorted() is stable, so prizes of the same level keep their configured order.
        return sorted(prizes, key=lambda p: prize_level(p.name))

    def get_winners_by_prize(self, prizes) -> dict[str, list[Winner]]:
        """Winners grouped by prize name, ordered from high to low prize level.

        Within each prize, winners are in winning time order.
        """
        result: dict[str, list[Winner]] = {}
        for prize in self.sort_prizes_by_level(prizes):
            if prize.name in result:
                continue
            result[prize.name] = [w for w in self._winners if w.prize.name == prize.name]
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        grouped = self.get_winners_by_prize(prizes)
        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as fh:
                writer = csv.writer(fh)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for winners in grouped.values():
                    for winner in winners:
                        writer.writerow([
                            winner.user.name,
                            winner.user.department,
                            winner.prize_name,
                            winner.won_at.strftime(TIME_FORMAT),
                        ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
