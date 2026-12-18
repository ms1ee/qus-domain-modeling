"""Winner recording, grouping, ordering and CSV-style export."""

from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User

_LEVEL_WORDS = {
    "special": 0,
    "grand": 0,
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
    "sixth": 6,
}
_UNRANKED = 99


def prize_level(name: str) -> int:
    """Rank a prize by its ordinal word (First=1, Second=2, ...). Lower is higher."""
    for token in re.findall(r"[a-z]+", (name or "").casefold()):
        if token in _LEVEL_WORDS:
            return _LEVEL_WORDS[token]
    return _UNRANKED


def _prize_name(prize: Prize | str) -> str:
    return prize.name if isinstance(prize, Prize) or hasattr(prize, "name") else str(prize)


@dataclass(frozen=True)
class Winner:
    """A single winning record."""

    user: User
    prize_name: str
    sequence: int
    won_at: datetime


class ResultManager:
    """Keeps the winner list and produces ordered summaries and exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(
            user=user,
            prize_name=_prize_name(prize),
            sequence=len(self._winners) + 1,
            won_at=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize, ordered by prize level (high to low), then by
        winning order within each prize."""
        indexed = sorted(
            enumerate(prizes),
            key=lambda item: (prize_level(_prize_name(item[1])), item[0]),
        )
        result: dict[str, list[Winner]] = {}
        for _, prize in indexed:
            name = _prize_name(prize)
            if name in result:
                continue
            winners = [w for w in self._winners if w.prize_name == name]
            result[name] = sorted(winners, key=lambda w: w.sequence)
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list to <cwd>/awards_result_YYYYMMDD.txt in CSV format."""
        grouped = self.get_winners_by_prize(prizes)
        rows = [w for winners in grouped.values() for w in winners]
        if not rows:
            return False, "No winners to export."

        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for winner in rows:
                    writer.writerow(
                        [
                            winner.user.name,
                            winner.user.department,
                            winner.prize_name,
                            winner.won_at.strftime("%Y-%m-%d %H:%M:%S"),
                        ]
                    )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
