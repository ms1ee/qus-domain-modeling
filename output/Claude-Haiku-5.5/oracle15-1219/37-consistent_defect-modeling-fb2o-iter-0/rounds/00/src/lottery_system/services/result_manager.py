"""Winner recording, grouping and CSV-style export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


@dataclass
class Winner:
    """A single winning record."""

    user: User
    prize_name: str
    winning_time: datetime
    sequence_in_prize: int


class ResultManager:
    """Keeps the complete winner list and exports it."""

    HEADER = ["Name", "Department", "Prize Name", "Winning Time"]

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner for the prize in winning order."""
        sequence = sum(1 for winner in self._winners if winner.prize_name == prize.name) + 1
        winner = Winner(
            user=user,
            prize_name=prize.name,
            winning_time=datetime.now(),
            sequence_in_prize=sequence,
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        """Return all winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict:
        """Return {prize name: [Winner, ...]} following the order of prizes."""
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            result[prize.name] = [
                winner for winner in self._winners if winner.prize_name == prize.name
            ]
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        """Export winners to awards_result_YYYYMMDD.txt in the current directory.

        Winners are ordered by prize level (high to low), then by winning time.
        """
        now = datetime.now()
        filename = f"awards_result_{now:%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            ordered_prizes = sorted(prizes, key=lambda prize: -prize.level)
            winners_by_prize = self.get_winners_by_prize(ordered_prizes)
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(self.HEADER)
                for prize_name, winners in winners_by_prize.items():
                    for winner in winners:
                        writer.writerow([
                            winner.user.name,
                            winner.user.department,
                            prize_name,
                            winner.winning_time.strftime("%Y-%m-%d %H:%M:%S"),
                        ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
