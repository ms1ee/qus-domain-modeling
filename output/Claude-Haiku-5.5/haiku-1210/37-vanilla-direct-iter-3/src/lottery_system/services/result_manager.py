"""Winner recording, ordering, and CSV export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.config import DEFAULT_CSV_DATE_FORMAT
from lottery_system.models import Prize, User

_LEVEL_WORDS = (
    ("first", 1),
    ("second", 2),
    ("third", 3),
    ("fourth", 4),
    ("fifth", 5),
)
_UNRANKED_LEVEL = 999


def prize_level(prize_name: str) -> int:
    """Map a prize name to its level (1 = highest). Unknown levels rank last."""
    lowered = prize_name.casefold()
    for word, level in _LEVEL_WORDS:
        if word in lowered:
            return level
    return _UNRANKED_LEVEL


def _ordered_prizes(prizes: list[Prize]) -> list[Prize]:
    """Sort prizes by level (high to low), then by configured order."""
    indexed = sorted(enumerate(prizes), key=lambda item: (prize_level(item[1].name), item[0]))
    result: list[Prize] = []
    seen: set[str] = set()
    for _, prize in indexed:
        if prize.name in seen:
            continue
        seen.add(prize.name)
        result.append(prize)
    return result


@dataclass
class Winner:
    """A single winning record."""

    user: User
    prize_name: str
    order: int
    won_at: datetime

    @property
    def name(self) -> str:
        return self.user.name

    @property
    def department(self) -> str:
        return self.user.department


class ResultManager:
    """Keeps the winner list and produces summaries and exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize) -> Winner:
        """Record a winner for a prize (Prize object or prize name)."""
        prize_name = prize.name if isinstance(prize, Prize) else str(prize)
        winner = Winner(
            user=user,
            prize_name=prize_name,
            order=len(self._winners) + 1,
            won_at=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        """All winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Winners grouped by prize name, ordered by prize level (high to low),
        then by winning time within each prize."""
        result: dict[str, list[Winner]] = {}
        for prize in _ordered_prizes(prizes):
            result[prize.name] = [w for w in self._winners if w.prize_name == prize.name]
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list as CSV-formatted txt in the current directory."""
        filename = f"awards_result_{datetime.now():{DEFAULT_CSV_DATE_FORMAT}}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            grouped = self.get_winners_by_prize(prizes)
            rows = [w for winners in grouped.values() for w in winners]
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for winner in rows:
                    writer.writerow(
                        [
                            winner.name,
                            winner.department,
                            winner.prize_name,
                            winner.won_at.strftime("%Y-%m-%d %H:%M:%S"),
                        ]
                    )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
