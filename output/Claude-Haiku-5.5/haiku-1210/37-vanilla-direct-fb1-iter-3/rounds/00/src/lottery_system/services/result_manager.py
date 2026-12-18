"""Winner recording, grouping, and CSV-style export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


PRIZE_LEVELS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5}


@dataclass(frozen=True)
class Winner:
    """A single winning record."""

    user: User
    prize_name: str
    winning_time: str
    sequence: int


def _level_key(prize_name: str) -> int:
    tokens = prize_name.split()
    if not tokens:
        return 99
    return PRIZE_LEVELS.get(tokens[0].casefold(), 99)


class ResultManager:
    """Stores winners and produces ordered results."""

    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(
            user=user,
            prize_name=prize.name,
            winning_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            sequence=len(self._winners) + 1,
        )
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict:
        """Map prize name -> winners, ordered by prize level (high to low),
        and by winning time within the same prize."""
        ordered_prizes = sorted(prizes, key=lambda p: _level_key(p.name))
        result: dict[str, list[Winner]] = {}
        for prize in ordered_prizes:
            matches = [w for w in self._winners if w.prize_name == prize.name]
            result[prize.name] = sorted(matches, key=lambda w: w.sequence)
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        """Export winners to current_dir/awards_result_YYYYMMDD.txt in CSV format."""
        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            grouped = self.get_winners_by_prize(prizes)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for prize_name, winners in grouped.items():
                    for winner in winners:
                        writer.writerow(
                            [
                                winner.user.name,
                                winner.user.department,
                                prize_name,
                                winner.winning_time,
                            ]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
