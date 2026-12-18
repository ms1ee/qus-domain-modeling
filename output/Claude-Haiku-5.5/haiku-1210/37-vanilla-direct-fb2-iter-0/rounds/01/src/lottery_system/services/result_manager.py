"""Winner recording, ordering, display support and CSV export."""
from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User

_LEVEL_PATTERN = re.compile(r"\b(first|second|third)\b", re.IGNORECASE)
_LEVEL_VALUES = {"first": 1, "second": 2, "third": 3}


def prize_level_rank(prize_name: str) -> int:
    """Lower rank means higher prize level (First=1, Second=2, Third=3)."""
    match = _LEVEL_PATTERN.search(prize_name)
    if match is None:
        return 99
    return _LEVEL_VALUES[match.group(1).lower()]


@dataclass(frozen=True)
class Winner:
    """A single winning record."""

    user: User
    prize_name: str
    sequence: int
    won_at: str


class ResultManager:
    """Stores winners and produces ordered results and exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner in winning order."""
        winner = Winner(
            user=user,
            prize_name=prize.name,
            sequence=len(self._winners) + 1,
            won_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        """Return all winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize, ordered from highest to lowest prize level.

        Within a prize, winners are ordered by winning time.
        """
        result: dict[str, list[Winner]] = {}
        for prize in sorted(prizes, key=lambda p: prize_level_rank(p.name)):
            if prize.name in result:
                continue
            result[prize.name] = sorted(
                (w for w in self._winners if w.prize_name == prize.name),
                key=lambda w: w.sequence,
            )
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the complete winner list to ./awards_result_YYYYMMDD.txt in CSV format."""
        grouped = self.get_winners_by_prize(prizes)
        rows = [w for winners in grouped.values() for w in winners]
        if not rows:
            return False, "No winners to export."

        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for winner in rows:
                    writer.writerow([
                        winner.user.name,
                        winner.user.department,
                        winner.prize_name,
                        winner.won_at,
                    ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
