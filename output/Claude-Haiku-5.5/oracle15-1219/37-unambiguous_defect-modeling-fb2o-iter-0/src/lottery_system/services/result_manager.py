"""Winner recording, ordering, display grouping and CSV-style export."""

from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from lottery_system.models import Prize, User

_ORDINAL_LEVELS = {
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
_ORDINAL_PATTERN = re.compile(r"\b(" + "|".join(_ORDINAL_LEVELS) + r")\b", re.IGNORECASE)
_UNRANKED_LEVEL = 1000

EXPORT_HEADER = ["Name", "Department", "Prize Name"]


def prize_level(prize_name: str) -> int:
    """Return the prize level (1 = highest) parsed from the prize name.

    Prizes without an ordinal word (e.g. 'First', 'Second') rank after ranked prizes.
    """
    match = _ORDINAL_PATTERN.search(prize_name or "")
    if match:
        return _ORDINAL_LEVELS[match.group(1).lower()]
    return _UNRANKED_LEVEL


@dataclass
class Winner:
    """A recorded winner of a prize."""

    user: User
    prize: Prize
    winning_order: int
    winning_time: datetime

    @property
    def prize_name(self) -> str:
        return self.prize.name


class ResultManager:
    """Keeps the complete winner list for a lottery session."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    @property
    def winners(self) -> list[Winner]:
        return list(self._winners)

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner in winning order."""
        winner = Winner(
            user=user,
            prize=prize,
            winning_order=len(self._winners) + 1,
            winning_time=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name; each list is in winning order."""
        result: dict[str, list[Winner]] = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            result.setdefault(winner.prize_name, []).append(winner)
        return result

    def get_sorted_winners(self, prizes: list[Prize]) -> list[Winner]:
        """Winners sorted by prize level (high to low), then prize sequence, then winning time."""
        index = {prize.name: i for i, prize in enumerate(prizes)}

        def key(winner: Winner) -> tuple[int, int, int]:
            return (
                prize_level(winner.prize_name),
                index.get(winner.prize_name, len(index)),
                winner.winning_order,
            )

        return sorted(self._winners, key=key)

    def _export_order(self, prizes: list[Prize]) -> list[Winner]:
        """Winners grouped by the given prize sequence, each group in winning order.

        Winners whose prize is not in `prizes` are appended at the end in winning order.
        """
        grouped = self.get_winners_by_prize(prizes)
        ordered: list[Winner] = []
        seen: set[str] = set()
        for prize in prizes:
            if prize.name in seen:
                continue
            seen.add(prize.name)
            ordered.extend(grouped.get(prize.name, []))
        for winner in self._winners:
            if winner.prize_name not in seen:
                ordered.append(winner)
        return ordered

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the complete winner list to current_dir/awards_result_YYYYMMDD.txt as CSV.

        The file starts with a header row (Name, Department, Prize Name), followed by one
        row per winner. Rows follow the prize sequence given, with winners of each prize in
        winning order. Lines end with '\\n'.
        """
        now = datetime.now()
        path = os.path.join(os.getcwd(), f"awards_result_{now:%Y%m%d}.txt")
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(EXPORT_HEADER)
                for winner in self._export_order(prizes):
                    writer.writerow([
                        winner.user.name,
                        winner.user.department,
                        winner.prize_name,
                    ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
