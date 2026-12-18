"""Winner recording, ordering, display support and CSV export."""
from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User

_LEVEL_WORDS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5}
_LEVEL_PATTERN = re.compile(r"\b(first|second|third|fourth|fifth)\b", re.IGNORECASE)
_UNRANKED_LEVEL = 999


def prize_level(prize_name: str) -> int:
    """Return the level of a prize (1 = highest). Prizes without a level rank last."""
    match = _LEVEL_PATTERN.search(prize_name or "")
    if not match:
        return _UNRANKED_LEVEL
    return _LEVEL_WORDS[match.group(1).lower()]


@dataclass(frozen=True)
class Winner:
    """A single winning record."""

    user: User
    prize_name: str
    win_order: int
    won_at: datetime


class ResultManager:
    """Maintains the winner list of a lottery session."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []
        self._winner_names: set[str] = set()

    def add_winner(self, user: User, prize: Prize | str) -> Winner:
        """Record a winner. Raises ValueError if the person has already won."""
        if user.name in self._winner_names:
            raise ValueError(f"{user.name} has already won a prize")
        prize_name = prize.name if isinstance(prize, Prize) else str(prize)
        winner = Winner(
            user=user,
            prize_name=prize_name,
            win_order=len(self._winners) + 1,
            won_at=datetime.now(),
        )
        self._winners.append(winner)
        self._winner_names.add(user.name)
        return winner

    def get_winners(self) -> list[Winner]:
        """Return all winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Return winners grouped by prize name, each group in winning order."""
        return {
            prize.name: [w for w in self._winners if w.prize_name == prize.name]
            for prize in prizes
        }

    def get_ordered_winners(self, prizes: list[Prize]) -> list[Winner]:
        """Return winners sorted by prize level (high to low), then by winning order."""
        ordered_prizes = sorted(enumerate(prizes), key=lambda item: (prize_level(item[1].name), item[0]))
        grouped = self.get_winners_by_prize(prizes)
        result: list[Winner] = []
        known_names = set()
        for _, prize in ordered_prizes:
            known_names.add(prize.name)
            result.extend(grouped.get(prize.name, []))
        # Winners of prizes not included in the given list are appended in winning order.
        result.extend(w for w in self._winners if w.prize_name not in known_names)
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list to current_dir/awards_result_YYYYMMDD.txt in CSV format."""
        ordered = self.get_ordered_winners(prizes)
        if not ordered:
            return False, "No winners to export."
        timestamp = datetime.now()
        path = os.path.join(os.getcwd(), f"awards_result_{timestamp:%Y%m%d}.txt")
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for winner in ordered:
                    writer.writerow([
                        winner.user.name,
                        winner.user.department,
                        winner.prize_name,
                        winner.won_at.strftime("%Y-%m-%d %H:%M:%S"),
                    ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Results successfully exported to {path}"
