"""Winner recording, ordering, display grouping and CSV-style export."""

from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass
from datetime import date, datetime

from lottery_system.models import Prize, User


_LEVEL_RE = re.compile(
    r"^\s*(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\b",
    re.IGNORECASE,
)
_LEVEL_WORDS = {
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
    "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10,
}


def prize_level(name: str) -> int | None:
    """Extract the prize level from names like 'First Prize - ...'. None if absent."""
    match = _LEVEL_RE.match(name)
    if not match:
        return None
    return _LEVEL_WORDS[match.group(1).lower()]


@dataclass
class Winner:
    user: User
    prize_name: str
    sequence: int
    won_at: datetime


class ResultManager:
    """Keeps the complete list of winners in winning order."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize) -> Winner:
        prize_name = prize if isinstance(prize, str) else prize.name
        winner = Winner(
            user=user,
            prize_name=prize_name,
            sequence=len(self._winners) + 1,
            won_at=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    @staticmethod
    def _ordered_prize_names(prizes) -> list[str]:
        """Order prizes by level (high to low); unleveled prizes follow in addition order."""
        names = [p if isinstance(p, str) else p.name for p in prizes]
        keyed = []
        for idx, name in enumerate(names):
            level = prize_level(name)
            keyed.append(((0, level, idx) if level is not None else (1, 0, idx), name))
        keyed.sort(key=lambda item: item[0])
        return [name for _, name in keyed]

    def get_winners_by_prize(self, prizes) -> dict:
        """Return {prize name: [Winner, ...]} ordered by prize level, then winning time."""
        result: dict[str, list[Winner]] = {}
        for name in self._ordered_prize_names(prizes):
            if name in result:
                continue
            winners = [w for w in self._winners if w.prize_name == name]
            winners.sort(key=lambda w: w.sequence)
            result[name] = winners
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        """Export the winner list to current_dir/awards_result_YYYYMMDD.txt (CSV format)."""
        grouped = self.get_winners_by_prize(prizes)
        filename = f"awards_result_{date.today():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for winners in grouped.values():
                    for w in winners:
                        writer.writerow([
                            w.user.name,
                            w.user.department,
                            w.prize_name,
                            w.won_at.strftime("%Y-%m-%d %H:%M:%S"),
                        ])
        except OSError as e:
            return False, f"Export failed: {e}"
        return True, f"Winner list successfully exported to {path}"
