"""Winner recording, summary and CSV export."""
from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User, prize_level

EXPORT_HEADER = ["Name", "Department", "Prize Name", "Winning Time"]
_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def _prize_name(prize) -> str:
    return prize if isinstance(prize, str) else prize.name


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize_name: str = ""
    winning_order: int = 0
    winning_time: datetime | None = None

    @property
    def name(self) -> str:
        return self.user.name

    @property
    def department(self) -> str:
        return self.user.department


class ResultManager:
    """Keeps the winner list in winning order and exports it."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []
        self._counter = 0

    def add_winner(self, user: User, prize) -> Winner:
        """Record a winner for a prize (Prize object or prize name)."""
        self._counter += 1
        winner = Winner(
            user=user,
            prize_name=_prize_name(prize),
            winning_order=self._counter,
            winning_time=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        """All winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict:
        """Map prize name -> winners of that prize in winning order, following `prizes` order."""
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            name = _prize_name(prize)
            result[name] = [w for w in self._winners if w.prize_name == name]
        return result

    def get_sorted_winners(self, prizes=None) -> list[Winner]:
        """Winners sorted by prize level (high to low), then prize sequence, then winning order."""
        names = [_prize_name(p) for p in (prizes or [])]

        def key(w: Winner):
            index = names.index(w.prize_name) if w.prize_name in names else len(names)
            return (prize_level(w.prize_name), index, w.winning_order)

        return sorted(self._winners, key=key)

    def export_to_csv(self, prizes, directory: str | None = None) -> tuple[bool, str]:
        """Export the winner list as CSV text into awards_result_YYYYMMDD.txt.

        Default directory is the current working directory.
        """
        if not self._winners:
            return False, "No winners to export."
        now = datetime.now()
        base_dir = directory or os.getcwd()
        path = os.path.join(base_dir, f"awards_result_{now:%Y%m%d}.txt")
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(EXPORT_HEADER)
                for winner in self.get_sorted_winners(prizes):
                    writer.writerow([
                        winner.name,
                        winner.department,
                        winner.prize_name,
                        winner.winning_time.strftime(_TIME_FORMAT) if winner.winning_time else "",
                    ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
