"""Winner recording, grouping and CSV export."""

import csv
import datetime
import os
from dataclasses import dataclass

from lottery_system.models import Prize, User, prize_level


@dataclass
class Winner:
    user: User
    prize_name: str
    winning_time: datetime.datetime
    sequence_number: int


class ResultManager:
    """Stores winners in winning order and produces summaries and exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(
            user=user,
            prize_name=prize.name,
            winning_time=datetime.datetime.now(),
            sequence_number=len(self._winners) + 1,
        )
        self._winners.append(winner)
        return winner

    @staticmethod
    def _sort_prizes(prizes: list[Prize]) -> list[Prize]:
        indexed = sorted(enumerate(prizes), key=lambda t: (prize_level(t[1].name), t[0]))
        return [prize for _, prize in indexed]

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Keys ordered by prize level (high to low); winners in winning order."""
        result: dict[str, list[Winner]] = {}
        for prize in self._sort_prizes(prizes):
            result[prize.name] = [w for w in self._winners if w.prize_name == prize.name]
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        stamp = datetime.datetime.now().strftime("%Y%m%d")
        path = os.path.join(os.getcwd(), f"awards_result_{stamp}.txt")
        try:
            with open(path, "w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for prize_name, winners in self.get_winners_by_prize(prizes).items():
                    for w in winners:
                        writer.writerow([
                            w.user.name,
                            w.user.department,
                            prize_name,
                            w.winning_time.strftime("%Y-%m-%d %H:%M:%S"),
                        ])
            return True, f"Results successfully exported to {path}"
        except OSError as exc:
            return False, f"Export failed: {exc}"
