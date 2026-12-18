"""Winner recording, ordering and CSV export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User, prize_level


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize_name: str
    winning_order: int
    winning_time: datetime


class ResultManager:
    """Keeps the global winner list and produces ordered results."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    @property
    def winners(self) -> list[Winner]:
        """All winners in winning order."""
        return list(self._winners)

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner. Raises ValueError if the person already won."""
        if any(w.user.name == user.name for w in self._winners):
            raise ValueError(f"'{user.name}' has already won a prize")
        winner = Winner(
            user=user,
            prize_name=prize.name,
            winning_order=len(self._winners) + 1,
            winning_time=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name, ordered by prize level (high to low).

        Within a prize, winners are ordered by winning time (winning order).
        """
        ordered = sorted(
            enumerate(prizes),
            key=lambda item: (prize_level(item[1].name), item[0]),
        )
        result: dict[str, list[Winner]] = {}
        for _, prize in ordered:
            winners = [w for w in self._winners if w.prize_name == prize.name]
            winners.sort(key=lambda w: w.winning_order)
            result[prize.name] = winners
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export all winners to current_dir/awards_result_YYYYMMDD.txt as CSV."""
        now = datetime.now()
        path = os.path.join(os.getcwd(), f"awards_result_{now:%Y%m%d}.txt")
        grouped = self.get_winners_by_prize(prizes)
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for winners in grouped.values():
                    for w in winners:
                        writer.writerow(
                            [
                                w.user.name,
                                w.user.department,
                                w.prize_name,
                                f"{w.winning_time:%Y-%m-%d %H:%M:%S}",
                            ]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Result successfully exported to {path}"
