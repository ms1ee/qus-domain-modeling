"""Winner recording, summarising and CSV export."""

from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User

_LEVEL_KEYWORDS = {"first": 1, "second": 2, "third": 3}


@dataclass
class Winner:
    """A single winning record."""

    user: User
    prize_name: str
    sequence: int
    timestamp: str


def _level_rank(prize_name: str, position: int) -> int:
    """Lower rank means higher prize level. Unknown levels follow configured order."""
    words = re.findall(r"[a-z]+", prize_name.lower())
    for word, rank in _LEVEL_KEYWORDS.items():
        if word in words:
            return rank
    return 100 + position


class ResultManager:
    """Keeps the winner list and produces summaries and exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize | str) -> Winner:
        prize_name = prize.name if isinstance(prize, Prize) else str(prize)
        winner = Winner(
            user=user,
            prize_name=prize_name,
            sequence=len(self._winners) + 1,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        """Return all winners in the order they were drawn."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name, each list in winning-time order."""
        result: dict[str, list[Winner]] = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            if winner.prize_name in result:
                result[winner.prize_name].append(winner)
        return result

    def get_sorted_winners(self, prizes: list[Prize]) -> list[Winner]:
        """Winners sorted by prize level (high to low), then winning time."""
        position = {prize.name: idx for idx, prize in enumerate(prizes)}
        default_pos = len(prizes)

        def key(winner: Winner) -> tuple[int, int]:
            pos = position.get(winner.prize_name, default_pos)
            return (_level_rank(winner.prize_name, pos), winner.sequence)

        return sorted(self._winners, key=key)

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list to current_dir/awards_result_YYYYMMDD.txt as CSV."""
        winners = self.get_sorted_winners(prizes)
        date_str = datetime.now().strftime("%Y%m%d")
        path = os.path.join(os.getcwd(), f"awards_result_{date_str}.txt")
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for winner in winners:
                    writer.writerow(
                        [
                            winner.user.name,
                            winner.user.department,
                            winner.prize_name,
                            winner.timestamp,
                        ]
                    )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"{len(winners)} winner(s) successfully exported to {path}"
