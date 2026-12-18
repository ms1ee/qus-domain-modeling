"""Winner recording, summary ordering and CSV/txt export."""
from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User

_LEVEL_PATTERN = re.compile(r"\b(first|second|third)\b", re.IGNORECASE)
_LEVEL_VALUES = {"first": 1, "second": 2, "third": 3}


def prize_level(prize_name: str) -> int:
    """Return the prize level rank (1 = highest). Unknown levels rank last."""
    match = _LEVEL_PATTERN.search(prize_name or "")
    if match is None:
        return 99
    return _LEVEL_VALUES[match.group(1).lower()]


@dataclass
class Winner:
    """A single winning record."""

    user: User
    prize_name: str
    sequence: int
    won_at: str


class ResultManager:
    """Keeps all winners of the current session."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []
        self._sequence = 0

    def add_winner(self, user: User, prize: Prize) -> Winner:
        self._sequence += 1
        winner = Winner(
            user=user,
            prize_name=prize.name,
            sequence=self._sequence,
            won_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        self._winners.append(winner)
        return winner

    def has_winners(self) -> bool:
        return bool(self._winners)

    def clear(self) -> None:
        self._winners.clear()
        self._sequence = 0

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name, each list in winning order."""
        result: dict[str, list[Winner]] = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            result.setdefault(winner.prize_name, []).append(winner)
        return result

    def get_sorted_winners(self, prizes: list[Prize]) -> list[Winner]:
        """Winners sorted by prize level (high to low), then by winning order."""
        order = {prize.name: idx for idx, prize in enumerate(prizes)}
        fallback_rank = len(order)
        return sorted(
            self._winners,
            key=lambda w: (
                prize_level(w.prize_name),
                order.get(w.prize_name, fallback_rank),
                w.sequence,
            ),
        )

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the full winner list to current_dir/awards_result_YYYYMMDD.txt."""
        if not self._winners:
            return False, "No winners to export."
        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for winner in self.get_sorted_winners(prizes):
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
