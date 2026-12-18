"""Winner tracking, level-based ordering and CSV export."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from lottery_system.models import Prize, User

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
_WORD_RE = re.compile(r"\b(" + "|".join(_ORDINAL_WORDS) + r")\b")
_DIGIT_RE = re.compile(r"\b(\d+)(?:st|nd|rd|th)\b")


def prize_level(prize_name: str) -> int | None:
    """Extract the prize level number (1 = highest) from the prize name, if present."""
    lowered = prize_name.casefold()
    match = _WORD_RE.search(lowered)
    if match:
        return _ORDINAL_WORDS[match.group(1)]
    match = _DIGIT_RE.search(lowered)
    if match:
        return int(match.group(1))
    return None


def sort_prizes_by_level(prizes) -> list[Prize]:
    """Sort prizes from high to low level.

    Levels come from the name (First > Second > Third). Prizes without a level keyword
    are placed after leveled prizes, ordered from the last drawn to the first drawn.
    """
    indexed = list(enumerate(prizes))

    def key(item):
        index, prize = item
        level = prize_level(prize.name)
        return (level if level is not None else 10**6, -index)

    return [prize for _, prize in sorted(indexed, key=key)]


@dataclass(frozen=True)
class Winner:
    """A winning record."""

    user: User
    prize_name: str
    order: int  # global winning order (1-based)


class ResultManager:
    """Maintains winners and produces ordered results."""

    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(user=user, prize_name=prize.name, order=len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict[str, list[Winner]]:
        """Winners grouped by prize name, prizes ordered high to low level,
        winners within a prize ordered by winning time."""
        result: dict[str, list[Winner]] = {}
        for prize in sort_prizes_by_level(prizes):
            winners = sorted(
                (w for w in self._winners if w.prize_name == prize.name),
                key=lambda w: w.order,
            )
            result[prize.name] = winners
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        """Export the complete winner list to current_dir/awards_result_YYYYMMDD.txt (CSV format)."""
        filename = f"awards_result_{datetime.now().strftime('%Y%m%d')}.txt"
        path = Path.cwd() / filename
        try:
            with path.open("w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Prize Name", "Winner Name", "Department", "Winning Order"])
                for prize_name, winners in self.get_winners_by_prize(prizes).items():
                    for winner in winners:
                        writer.writerow(
                            [prize_name, winner.user.name, winner.user.department, winner.order]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
