"""Winner recording, ordering, display grouping and CSV export."""
from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User, normalize

_ORDINAL_WORDS = {
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
    "sixth": 6,
    "seventh": 7,
    "eighth": 8,
    "ninth": 9,
    "tenth": 10,
}
_UNKNOWN_LEVEL = 10**6


def prize_level(name: str) -> int:
    """Return the prize level (lower number = higher prize). Unknown levels rank last."""
    match = re.match(r"\s*([A-Za-z]+)\s+Prize", name, re.IGNORECASE)
    if match and match.group(1).lower() in _ORDINAL_WORDS:
        return _ORDINAL_WORDS[match.group(1).lower()]
    match = re.match(r"\s*(\d+)(?:st|nd|rd|th)\s+Prize", name, re.IGNORECASE)
    if match:
        return int(match.group(1))
    return _UNKNOWN_LEVEL


def sort_prizes_by_level(prizes: list[Prize]) -> list[Prize]:
    """Sort prizes from high level to low level, keeping addition order for ties."""
    return sorted(prizes, key=lambda prize: prize_level(prize.name))


@dataclass(frozen=True)
class Winner:
    user: User
    prize_name: str
    order: int
    won_at: str


class ResultManager:
    """Stores winners in winning order and produces summaries and exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner. Raises ValueError if the person already won."""
        key = normalize(user.name)
        if any(normalize(existing.user.name) == key for existing in self._winners):
            raise ValueError(f"{user.name} has already won a prize.")
        winner = Winner(
            user=user,
            prize_name=prize.name,
            order=len(self._winners) + 1,
            won_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        self._winners.append(winner)
        return winner

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Map prize name -> winners in winning order (prize order preserved)."""
        grouped: dict[str, list[Winner]] = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            if winner.prize_name in grouped:
                grouped[winner.prize_name].append(winner)
        return grouped

    def get_ranked_winners(self, prizes: list[Prize]) -> list[Winner]:
        """All winners ordered by prize level (high to low), then winning order."""
        grouped = self.get_winners_by_prize(prizes)
        ranked: list[Winner] = []
        for prize in sort_prizes_by_level(prizes):
            ranked.extend(grouped.get(prize.name, []))
        return ranked

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the ranked winner list to current_dir/awards_result_YYYYMMDD.txt as CSV."""
        now = datetime.now()
        path = os.path.join(os.getcwd(), f"awards_result_{now:%Y%m%d}.txt")
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for winner in self.get_ranked_winners(prizes):
                    writer.writerow(
                        [
                            winner.user.name,
                            winner.user.department,
                            winner.prize_name,
                            winner.won_at,
                        ]
                    )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
