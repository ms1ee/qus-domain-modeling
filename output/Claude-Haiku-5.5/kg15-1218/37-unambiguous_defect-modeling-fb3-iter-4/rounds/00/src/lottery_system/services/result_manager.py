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
        today = date.today()
        path = os.path.join(os.getcwd(), f"awards_result_{today:%Y%m%d}.txt")
        try:
            grouped = self.get_winners_by_prize(prizes)
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(
                    ["Prize Level", "Prize Name", "Winning Order", "Name",
                     "Department", "Winning Time"]
                )
                for prize_name, winners in grouped.items():
                    for winner in winners:
                        writer.writerow([
                            prize_level(prize_name),
                            prize_name,
                            winner.winning_order,
                            winner.user.name,
                            winner.user.department,
                            winner.winning_time.strftime("%Y-%m-%d %H:%M:%S"),
                        ])
            return True, f"Results successfully exported to {path}"
        except OSError as exc:
            return False, f"Export failed: {exc}"
