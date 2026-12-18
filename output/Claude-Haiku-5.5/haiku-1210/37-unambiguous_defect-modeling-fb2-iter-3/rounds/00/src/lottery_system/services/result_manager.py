"""Winner tracking, summary grouping and CSV-style export."""
from __future__ import annotations

import csv
import os
from dataclasses import dataclass, field
from datetime import datetime
from typing import Iterable

from lottery_system.models import Prize, User, prize_level


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize_name: str = ""
    winning_order: int = 0
    winning_time: datetime = field(default_factory=datetime.now)


def sort_prizes_by_level(prizes: Iterable[Prize]) -> list[Prize]:
    """Sort prizes from high level to low level, keeping sequence order within a level."""
    indexed = list(enumerate(prizes))
    indexed.sort(key=lambda item: (prize_level(item[1].name), item[0]))
    return [prize for _, prize in indexed]


class ResultManager:
    """Maintains the winner list and exports it."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    @property
    def winners(self) -> list[Winner]:
        return list(self._winners)

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner for a prize."""
        prize_name = getattr(prize, "name", str(prize))
        winner = Winner(
            user=user,
            prize_name=prize_name,
            winning_order=len(self._winners) + 1,
            winning_time=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_winners_by_prize(self, prizes: Iterable[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name, ordered by winning order."""
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            result.setdefault(prize.name, [])
        for winner in sorted(self._winners, key=lambda w: w.winning_order):
            if winner.prize_name in result:
                result[winner.prize_name].append(winner)
        return result

    def export_to_csv(self, prizes: Iterable[Prize]) -> tuple[bool, str]:
        """Export the winner list to current_dir/awards_result_YYYYMMDD.txt as CSV."""
        try:
            ordered = sort_prizes_by_level(prizes)
            path = os.path.join(os.getcwd(), f"awards_result_{datetime.now():%Y%m%d}.txt")
            grouped = self.get_winners_by_prize(ordered)
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(
                    ["Prize Level", "Prize Name", "Winning Order", "Name", "Department", "Winning Time"]
                )
                for prize in ordered:
                    for winner in grouped.get(prize.name, []):
                        writer.writerow(
                            [
                                prize_level(prize.name),
                                prize.name,
                                winner.winning_order,
                                winner.user.name,
                                winner.user.department,
                                winner.winning_time.strftime("%Y-%m-%d %H:%M:%S"),
                            ]
                        )
            return True, f"Winner list successfully exported to {path}"
        except OSError as exc:
            return False, f"Export failed: {exc}"
