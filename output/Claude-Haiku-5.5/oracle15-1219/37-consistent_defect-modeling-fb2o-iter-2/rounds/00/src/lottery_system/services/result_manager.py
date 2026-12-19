"""Winner recording, grouping, and CSV/txt export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User

EXPORT_HEADER = ["Name", "Department", "Prize Name", "Winning Time"]
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


@dataclass
class Winner:
    """A single winning record."""

    user: User
    prize: Prize
    winning_time: datetime
    winning_order: int


def sort_prizes_by_level(prizes: list[Prize]) -> list[Prize]:
    """Sort prizes from high level (level 1) to low; ties keep the lottery order."""
    return sorted(prizes, key=lambda prize: prize.level)


class ResultManager:
    """Keeps the winner list and produces summaries and exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(
            user=user,
            prize=prize,
            winning_time=datetime.now(),
            winning_order=len(self._winners) + 1,
        )
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Winners grouped by prize name, in winning time order within each prize."""
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            matches = [w for w in self._winners if w.prize.name == prize.name]
            matches.sort(key=lambda w: w.winning_order)
            result[prize.name] = matches
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list to awards_result_YYYYMMDD.txt in the current directory."""
        try:
            file_name = f"awards_result_{datetime.now().strftime('%Y%m%d')}.txt"
            path = os.path.join(os.getcwd(), file_name)
            ordered_prizes = sort_prizes_by_level(prizes)
            grouped = self.get_winners_by_prize(ordered_prizes)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(EXPORT_HEADER)
                for prize in ordered_prizes:
                    for winner in grouped.get(prize.name, []):
                        writer.writerow(
                            [
                                winner.user.name,
                                winner.user.department,
                                prize.name,
                                winner.winning_time.strftime(TIME_FORMAT),
                            ]
                        )
            return True, f"Winner list successfully exported to {path}"
        except OSError as exc:
            return False, f"Export failed: {exc}"
