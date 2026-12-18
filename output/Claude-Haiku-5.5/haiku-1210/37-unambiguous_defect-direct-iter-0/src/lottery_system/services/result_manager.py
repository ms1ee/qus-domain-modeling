"""Winner recording, ordering, display grouping and CSV-style export."""

from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User

_LEVEL_WORDS = {
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
    "sixth": 6,
}
_LEVEL_PATTERN = re.compile(r"^\s*(first|second|third|fourth|fifth|sixth)\b", re.IGNORECASE)


@dataclass(frozen=True)
class Winner:
    user: User
    prize_name: str
    sequence: int = 0


def prize_level(name: str) -> int:
    """Numeric level from a name such as 'Second Prize - ...'; unknown levels sort last."""
    match = _LEVEL_PATTERN.match(name or "")
    if match:
        return _LEVEL_WORDS[match.group(1).lower()]
    return 999


def ordered_prizes(prizes: list[Prize]) -> list[Prize]:
    """Sort prizes by level (high to low); ties keep their configured order."""
    indexed = sorted(enumerate(prizes), key=lambda item: (prize_level(item[1].name), item[0]))
    return [prize for _, prize in indexed]


class ResultManager:
    def __init__(self) -> None:
        self._winners: list[Winner] = []
        self._counter = 0

    def add_winner(self, user: User, prize: Prize | str) -> None:
        prize_name = getattr(prize, "name", prize)
        self._counter += 1
        self._winners.append(Winner(user=user, prize_name=str(prize_name), sequence=self._counter))

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            result[prize.name] = [w for w in self._winners if w.prize_name == prize.name]
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        ordered = ordered_prizes(prizes)
        grouped = self.get_winners_by_prize(ordered)
        file_path = os.path.join(os.getcwd(), f"awards_result_{datetime.now():%Y%m%d}.txt")
        try:
            with open(file_path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Prize", "Winning Order", "Name", "Department"])
                for prize in ordered:
                    for order, winner in enumerate(grouped.get(prize.name, []), start=1):
                        writer.writerow(
                            [prize.name, order, winner.user.name, winner.user.department]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Results successfully exported to {file_path}"
