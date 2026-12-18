"""Winner recording, ordering and CSV export."""

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User

_LEVEL_WORDS: list[tuple[str, int]] = [
    ("first", 1),
    ("second", 2),
    ("third", 3),
    ("fourth", 4),
    ("fifth", 5),
    ("sixth", 6),
    ("seventh", 7),
    ("eighth", 8),
    ("ninth", 9),
    ("tenth", 10),
]


@dataclass(frozen=True)
class Winner:
    """A winning record."""

    user: User
    prize_name: str


def prize_level(name: str) -> float:
    """Return numeric prize level (1 = highest). Unknown levels sort last."""
    lowered = str(name).casefold()
    for word, level in _LEVEL_WORDS:
        if re.search(r"\b" + word + r"\b", lowered):
            return level
    return float("inf")


def sort_prizes_by_level(prizes: list[Prize]) -> list[Prize]:
    """Sort prizes from high level to low; ties keep configured order."""
    indexed = list(enumerate(prizes))
    indexed.sort(key=lambda item: (prize_level(item[1].name), item[0]))
    return [prize for _, prize in indexed]


def _prize_name_of(prize) -> str:
    """Accept either a Prize object or a plain prize name."""
    if isinstance(prize, str):
        return prize
    return prize.name


class ResultManager:
    """Stores winners in winning order and produces summaries/exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize) -> None:
        self._winners.append(Winner(user=user, prize_name=_prize_name_of(prize)))

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name, ordered by prize level (high to low).

        Within each prize, winners keep their winning time order.
        """
        result: dict[str, list[Winner]] = {}
        for prize in sort_prizes_by_level(prizes):
            if prize.name in result:
                continue
            result[prize.name] = [w for w in self._winners if w.prize_name == prize.name]
        return result

    def _ordered_winners(self, prizes: list[Prize]) -> list[Winner]:
        """Return all recorded winners ordered by prize level, prize order, then winning order."""
        prize_index: dict[str, int] = {}
        for index, prize in enumerate(prizes):
            prize_index.setdefault(prize.name, index)
        fallback_index = len(prizes)

        indexed = list(enumerate(self._winners))
        indexed.sort(
            key=lambda item: (
                prize_level(item[1].prize_name),
                prize_index.get(item[1].prize_name, fallback_index),
                item[0],
            )
        )
        return [winner for _, winner in indexed]

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list as CSV rows into a .txt file in the current directory.

        Each row: Name, Department, Prize Name. Rows are ordered by prize level
        (high to low), then by winning time order within each prize. No header row.
        """
        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            ordered = self._ordered_winners(prizes)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                for winner in ordered:
                    writer.writerow(
                        [winner.user.name, winner.user.department, winner.prize_name]
                    )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
