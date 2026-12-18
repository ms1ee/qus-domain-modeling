"""Winner recording, summaries and CSV-style export."""

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime

from ..models import Prize, User

_LEVEL_PATTERN = re.compile(r"^\s*(First|Second|Third)\b", re.IGNORECASE)
_LEVEL_VALUES = {"first": 1, "second": 2, "third": 3}


def get_prize_level(prize: Prize) -> int:
    """Lower number means higher level. Unknown levels go last."""
    match = _LEVEL_PATTERN.match(prize.name)
    if match:
        return _LEVEL_VALUES[match.group(1).lower()]
    return 99


def sort_prizes_by_level(prizes) -> list[Prize]:
    """Sort prizes from high to low level; ties keep their configured order."""
    return sorted(prizes, key=get_prize_level)


@dataclass
class Winner:
    user: User
    prize: Prize
    winning_order: int
    winning_time: datetime


class ResultManager:
    """Keeps the winner list in winning order and exports it."""

    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user, prize) -> Winner:
        winner = Winner(
            user=user,
            prize=prize,
            winning_order=len(self._winners) + 1,
            winning_time=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict:
        """Map prize name to its winners (in winning order), keyed in the given prize order."""
        result: dict[str, list[Winner]] = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            if winner.prize.name in result:
                result[winner.prize.name].append(winner)
        return result

    def export_to_csv(self, prizes):
        """Export winners to current_dir/awards_result_YYYYMMDD.txt in CSV format."""
        ordered = sort_prizes_by_level(prizes)
        by_prize = self.get_winners_by_prize(ordered)
        path = os.path.join(os.getcwd(), f"awards_result_{datetime.now():%Y%m%d}.txt")
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for prize in ordered:
                    for winner in by_prize.get(prize.name, []):
                        writer.writerow([
                            winner.user.name,
                            winner.user.department,
                            winner.prize.name,
                            winner.winning_time.strftime("%Y-%m-%d %H:%M:%S"),
                        ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
