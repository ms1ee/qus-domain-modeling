"""Winner recording, sorting, display grouping and CSV export."""

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime

from ..models import Prize, User

_LEVEL_WORDS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5}
_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def level_rank(prize_name: str) -> int:
    """Rank a prize by its level keyword (First=1 ... Third=3). Unknown -> 99."""
    lowered = prize_name.casefold()
    for word, rank in _LEVEL_WORDS.items():
        if re.search(r"\b" + word + r"\b", lowered):
            return rank
    return 99


@dataclass
class Winner:
    user: User
    prize: Prize
    sequence: int = 0
    won_at: datetime | None = None


class ResultManager:
    """Keeps the winner records of the whole event."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []
        self._counter = 0

    def add_winner(self, user: User, prize: Prize) -> None:
        self._counter += 1
        self._winners.append(
            Winner(user=user, prize=prize, sequence=self._counter, won_at=datetime.now())
        )

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Winners grouped by prize name, in winning order within each prize."""
        result: dict[str, list[Winner]] = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            result.setdefault(winner.prize.name, []).append(winner)
        return result

    def sorted_winners(self, prizes: list[Prize]) -> list[Winner]:
        """All winners ordered by prize level (high to low), then winning time."""
        order = {prize.name: index for index, prize in enumerate(prizes)}
        return sorted(
            self._winners,
            key=lambda w: (
                level_rank(w.prize.name),
                order.get(w.prize.name, len(order)),
                w.sequence,
            ),
        )

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list to current_dir/awards_result_YYYYMMDD.txt as CSV."""
        path = os.path.join(os.getcwd(), f"awards_result_{datetime.now():%Y%m%d}.txt")
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for winner in self.sorted_winners(prizes):
                    writer.writerow([
                        winner.user.name,
                        winner.user.department,
                        winner.prize.name,
                        winner.won_at.strftime(_TIME_FORMAT) if winner.won_at else "",
                    ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
