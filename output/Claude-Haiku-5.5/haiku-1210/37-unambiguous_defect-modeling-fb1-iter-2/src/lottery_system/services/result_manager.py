"""Winner recording, summarizing and CSV-style export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User

LEVEL_KEYWORDS = (("first", 1), ("second", 2), ("third", 3))
UNRANKED_LEVEL = 99


def prize_level(prize_name: str) -> int:
    """Return the level of a prize (1 = highest). Unrecognized prizes rank last."""
    lowered = str(prize_name).casefold()
    for keyword, level in LEVEL_KEYWORDS:
        if keyword in lowered:
            return level
    return UNRANKED_LEVEL


def _name_of(prize) -> str:
    """Accept either a Prize object or a plain prize name."""
    return prize.name if isinstance(prize, Prize) else str(prize)


def sort_prizes_by_level(prizes):
    """Sort prizes from high to low level, keeping lottery order within a level."""
    return sorted(prizes, key=lambda p: prize_level(_name_of(p)))


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize: object  # Prize (or prize name)
    winning_order: int
    won_at: datetime


class ResultManager:
    """Stores winners and produces summaries and exports."""

    EXPORT_HEADER = ["Prize Level", "Prize Name", "Winning Order", "Name", "Department"]

    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user, prize):
        """Record a winner for a prize. Returns the Winner."""
        prize_name = _name_of(prize)
        order = sum(1 for w in self._winners if _name_of(w.prize) == prize_name) + 1
        winner = Winner(user=user, prize=prize, winning_order=order, won_at=datetime.now())
        self._winners.append(winner)
        return winner

    def get_winners_by_prize(self, prizes):
        """Return {prize name: [Winner, ...]} in the order the prizes were given,
        with winners sorted by winning order."""
        result = {}
        for prize in prizes:
            prize_name = _name_of(prize)
            if prize_name in result:
                continue
            winners = sorted(
                (w for w in self._winners if _name_of(w.prize) == prize_name),
                key=lambda w: w.winning_order,
            )
            result[prize_name] = winners
        return result

    def export_to_csv(self, prizes):
        """Export the winner list to awards_result_YYYYMMDD.txt in the current directory,
        ordered by prize level (high to low), then winning order.

        Returns (success, message).
        """
        file_path = os.path.join(os.getcwd(), f"awards_result_{datetime.now():%Y%m%d}.txt")
        winners_map = self.get_winners_by_prize(prizes)
        try:
            with open(file_path, "w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow(self.EXPORT_HEADER)
                for prize in sort_prizes_by_level(prizes):
                    prize_name = _name_of(prize)
                    level = prize_level(prize_name)
                    for winner in winners_map.get(prize_name, []):
                        writer.writerow([
                            level,
                            prize_name,
                            winner.winning_order,
                            winner.user.name,
                            winner.user.department,
                        ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {file_path}"
