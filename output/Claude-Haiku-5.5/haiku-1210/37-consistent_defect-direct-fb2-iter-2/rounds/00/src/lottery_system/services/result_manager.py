"""Winner tracking, ordered summaries and CSV/txt export."""

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User

CSV_HEADER = ["Name", "Department", "Prize Name", "Winning Time"]
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize_name: str
    sequence: int
    winning_time: datetime


def prize_rank(name: str) -> int:
    """Return a sort rank for a prize name: lower is higher level.

    First > Second > Third; any other prize keeps its position after these.
    """
    lower = name.casefold()
    if re.search(r"\bfirst\b", lower):
        return 1
    if re.search(r"\bsecond\b", lower):
        return 2
    if re.search(r"\bthird\b", lower):
        return 3
    return 100


def _prize_name(prize) -> str:
    return prize.name if isinstance(prize, Prize) else str(prize)


class ResultManager:
    """Keeps the complete winner list for the lottery session."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> None:
        name = _prize_name(prize)
        sequence = sum(1 for w in self._winners if w.prize_name == name) + 1
        self._winners.append(
            Winner(user=user, prize_name=name, sequence=sequence, winning_time=datetime.now())
        )

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name, ordered by prize level (high to low),
        and by winning time within the same prize."""
        indexed = list(enumerate(prizes))
        indexed.sort(key=lambda item: (prize_rank(_prize_name(item[1])), item[0]))
        result: dict[str, list[Winner]] = {}
        for _, prize in indexed:
            name = _prize_name(prize)
            if name in result:
                continue
            winners = [w for w in self._winners if w.prize_name == name]
            winners.sort(key=lambda w: (w.winning_time, w.sequence))
            result[name] = winners
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list to current_dir/awards_result_YYYYMMDD.txt in CSV format."""
        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        grouped = self.get_winners_by_prize(prizes)
        try:
            with open(path, "w", encoding="utf-8", newline="") as fh:
                writer = csv.writer(fh)
                writer.writerow(CSV_HEADER)
                for prize_name, winners in grouped.items():
                    for winner in winners:
                        writer.writerow(
                            [
                                winner.user.name,
                                winner.user.department,
                                prize_name,
                                winner.winning_time.strftime(TIME_FORMAT),
                            ]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
