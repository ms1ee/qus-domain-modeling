"""Winner recording, grouping, and CSV-style export."""

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


@dataclass(frozen=True)
class Winner:
    """A winning record.

    user: the winning participant.
    prize_name: name of the prize won.
    order: winning order within the same prize (1-based).
    sequence: global winning order across all prizes (1-based).
    """

    user: User
    prize_name: str
    order: int = 1
    sequence: int = 1


_LEVEL_PATTERN = re.compile(
    r"\b(first|second|third|1st|2nd|3rd|level\s*([123])|prize\s*([123]))\b",
    re.IGNORECASE,
)
_LEVEL_RANKS = {"first": 1, "second": 2, "third": 3, "1st": 1, "2nd": 2, "3rd": 3}


def _prize_rank(name: str) -> int:
    """Lower rank means higher prize level. Unlisted levels go last."""
    match = _LEVEL_PATTERN.search(name)
    if not match:
        return 999
    word = match.group(1).lower()
    if word in _LEVEL_RANKS:
        return _LEVEL_RANKS[word]
    digit = match.group(2) or match.group(3)
    return int(digit) if digit else 999


class ResultManager:
    """Keeps the winner list in winning-time order."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner for a prize."""
        order = sum(1 for winner in self._winners if winner.prize_name == prize.name) + 1
        winner = Winner(
            user=user,
            prize_name=prize.name,
            order=order,
            sequence=len(self._winners) + 1,
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        """Return all winners in winning-time order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name, ordered from highest prize level to lowest.

        Within the same prize, winners keep their winning-time order. Winners whose
        prize is not in ``prizes`` are still included (after the listed prizes) so
        the complete winner list is never lost.
        """
        indexed = sorted(
            enumerate(prizes),
            key=lambda item: (_prize_rank(item[1].name), item[0]),
        )
        grouped: dict[str, list[Winner]] = {}
        for _, prize in indexed:
            if prize.name in grouped:
                continue
            grouped[prize.name] = [
                winner for winner in self._winners if winner.prize_name == prize.name
            ]

        for winner in self._winners:
            if winner.prize_name not in grouped:
                grouped[winner.prize_name] = [
                    w for w in self._winners if w.prize_name == winner.prize_name
                ]
        return grouped

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the complete winner list to awards_result_YYYYMMDD.txt in the current directory.

        CSV columns: Name, Department, Prize Name. Rows are ordered by prize level
        (high to low), then by winning time within the same prize. Lines end with '\\n'.
        """
        try:
            grouped = self.get_winners_by_prize(prizes)
            filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
            path = os.path.join(os.getcwd(), filename)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(["Name", "Department", "Prize Name"])
                for prize_name, winners in grouped.items():
                    for winner in winners:
                        writer.writerow(
                            [winner.user.name, winner.user.department, prize_name]
                        )
            return True, f"Results successfully exported to {path}"
        except OSError as exc:
            return False, f"Export failed: {exc}"
