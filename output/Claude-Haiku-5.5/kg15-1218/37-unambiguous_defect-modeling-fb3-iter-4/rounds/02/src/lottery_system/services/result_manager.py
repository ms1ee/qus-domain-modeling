"""Winner recording, grouping, and CSV export."""
import csv
import os
from dataclasses import dataclass
from datetime import date, datetime

from lottery_system.models import User

LEVEL_KEYWORDS = (("First", 1), ("Second", 2), ("Third", 3))
UNRANKED_LEVEL = 4


def prize_level(prize_name: str) -> int:
    """1 = highest. Preset prizes are ranked by keyword; custom prizes come last."""
    for keyword, level in LEVEL_KEYWORDS:
        if prize_name.startswith(keyword):
            return level
    return UNRANKED_LEVEL


@dataclass
class Winner:
    user: User
    prize_name: str
    winning_order: int
    winning_time: datetime


class ResultManager:
    """Maintains the winner list for the current lottery."""

    def __init__(self):
        self._winners: list[Winner] = []

    @property
    def winners(self) -> list[Winner]:
        return list(self._winners)

    def add_winner(self, user, prize) -> Winner:
        winner = Winner(
            user=user,
            prize_name=prize.name,
            winning_order=len(self._winners) + 1,
            winning_time=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_winners_by_prize(self, prizes) -> dict:
        """Return {prize name: [Winner, ...]} ordered by prize level (high to low),
        with winners inside each prize in winning order."""
        ordered = sorted(prizes, key=lambda p: prize_level(p.name))
        result: dict = {}
        for prize in ordered:
            if prize.name in result:
                continue
            matched = [w for w in self._winners if w.prize_name == prize.name]
            matched.sort(key=lambda w: w.winning_order)
            result[prize.name] = matched
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        """Export the complete winner list as CSV (Name, Department, Prize Name) to
        ./awards_result_YYYYMMDD.txt, ordered by prize level then winning order."""
        today = date.today()
        path = os.path.join(os.getcwd(), f"awards_result_{today:%Y%m%d}.txt")
        try:
            # Include every recorded winner, not only those whose prize is in `prizes`.
            ordered = sorted(
                self._winners,
                key=lambda w: (prize_level(w.prize_name), w.winning_order),
            )
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name"])
                for winner in ordered:
                    writer.writerow([
                        winner.user.name,
                        winner.user.department,
                        winner.prize_name,
                    ])
            return True, f"Results successfully exported to {path}"
        except OSError as exc:
            return False, f"Export failed: {exc}"
