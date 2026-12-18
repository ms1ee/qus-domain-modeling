"""Winner tracking, summaries and CSV export."""

from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User

_LEVEL_PATTERN = re.compile(r"\b(first|second|third)\b", re.IGNORECASE)
_LEVEL_VALUES = {"first": 1, "second": 2, "third": 3}
_UNRANKED_LEVEL = 4


def prize_level(name: str) -> int:
    """Lower number means higher prize level. Unrecognised names rank last."""
    match = _LEVEL_PATTERN.search(name)
    if match is None:
        return _UNRANKED_LEVEL
    return _LEVEL_VALUES[match.group(1).lower()]


@dataclass
class Winner:
    user: User
    prize_name: str
    winning_order: int
    winning_time: datetime
    prize_sequence: int = 0  # 1-based winning order within the same prize


class ResultManager:
    """Maintains the global winner list and produces result views."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []
        self._prize_counts: dict[str, int] = {}

    @property
    def winners(self) -> list[Winner]:
        return list(self._winners)

    def has_winner(self, user: User) -> bool:
        return any(w.user.name == user.name for w in self._winners)

    def add_winner(self, user: User, prize: Prize) -> Winner:
        if self.has_winner(user):
            raise ValueError(f"{user.name} has already won a prize.")
        sequence = self._prize_counts.get(prize.name, 0) + 1
        self._prize_counts[prize.name] = sequence
        winner = Winner(
            user=user,
            prize_name=prize.name,
            winning_order=len(self._winners) + 1,
            winning_time=datetime.now(),
            prize_sequence=sequence,
        )
        self._winners.append(winner)
        return winner

    def get_winners_by_prize(self, prizes) -> dict[str, list[Winner]]:
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            result[prize.name] = [w for w in self._winners if w.prize_name == prize.name]
        return result

    @staticmethod
    def sort_prizes_by_level(prizes) -> list[Prize]:
        """Sort prizes from highest level to lowest; ties keep configured order."""
        indexed = list(enumerate(prizes))
        indexed.sort(key=lambda item: (prize_level(item[1].name), item[0]))
        return [prize for _, prize in indexed]

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        ordered = self.sort_prizes_by_level(prizes)
        grouped = self.get_winners_by_prize(ordered)
        file_name = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), file_name)
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for prize in ordered:
                    for winner in grouped.get(prize.name, []):
                        writer.writerow([
                            winner.user.name,
                            winner.user.department,
                            winner.prize_name,
                            winner.prize_sequence,
                        ])
        except OSError as exc:
            return False, f"Export failed: cannot write '{path}': {exc}"
        return True, f"Winner list successfully exported to {path}"
