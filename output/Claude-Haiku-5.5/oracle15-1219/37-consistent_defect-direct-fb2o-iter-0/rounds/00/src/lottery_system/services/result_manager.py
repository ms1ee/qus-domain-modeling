"""Winner recording, ordered summaries and CSV-style export."""

import csv
import os
import re
from dataclasses import dataclass
from datetime import date, datetime

from lottery_system.models import User

_LEVEL_PATTERN = re.compile(r"\b(first|second|third)\b", re.IGNORECASE)
_LEVELS = {"first": 1, "second": 2, "third": 3}


def prize_level(name):
    """Return a numeric prize level (1 = highest). Unknown levels sort last."""
    match = _LEVEL_PATTERN.search(name or "")
    if match is None:
        return 99
    return _LEVELS[match.group(1).lower()]


@dataclass
class Winner:
    """A single winning record."""

    user: User
    prize_name: str
    win_time: datetime
    sequence: int


class ResultManager:
    """Stores winners and produces summaries and exports."""

    def __init__(self):
        self._winners = []
        self._sequence = 0

    def add_winner(self, user, prize):
        """Record a winner for a prize (Prize object or prize name)."""
        prize_name = prize if isinstance(prize, str) else prize.name
        self._sequence += 1
        winner = Winner(user, prize_name, datetime.now(), self._sequence)
        self._winners.append(winner)
        return winner

    def get_winners_by_prize(self, prizes):
        """Return {prize name: [Winner, ...]} ordered by prize level (high to low).

        Within each prize, winners are ordered by winning time.
        """
        ordered_prizes = sorted(prizes, key=lambda prize: prize_level(prize.name))
        result = {}
        for prize in ordered_prizes:
            matches = [winner for winner in self._winners if winner.prize_name == prize.name]
            result[prize.name] = sorted(matches, key=lambda winner: winner.sequence)
        return result

    def get_all_winners(self, prizes):
        """Return a flat list of winners in summary order."""
        flat = []
        for winners in self.get_winners_by_prize(prizes).values():
            flat.extend(winners)
        return flat

    def export_to_csv(self, prizes):
        """Export the winner list to current_dir/awards_result_YYYYMMDD.txt as CSV."""
        filename = f"awards_result_{date.today().strftime('%Y%m%d')}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for winner in self.get_all_winners(prizes):
                    writer.writerow([
                        winner.user.name,
                        winner.user.department,
                        winner.prize_name,
                        winner.win_time.strftime("%Y-%m-%d %H:%M:%S"),
                    ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
