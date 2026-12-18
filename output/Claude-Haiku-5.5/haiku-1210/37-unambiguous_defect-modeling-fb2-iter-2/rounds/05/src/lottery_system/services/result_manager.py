"""Winner recording, grouping and CSV-format export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime


@dataclass
class Winner:
    """A winning record."""

    user: object
    prize: object
    winning_order: int
    won_at: datetime


def _effective_level(prize):
    """Return the prize level; infer from the name when not explicitly set."""
    level = getattr(prize, "level", 0) or 0
    if level:
        return level
    lowered = (getattr(prize, "name", "") or "").strip().lower()
    if lowered.startswith("first prize"):
        return 3
    if lowered.startswith("second prize"):
        return 2
    if lowered.startswith("third prize"):
        return 1
    return 0


class ResultManager:
    """Keeps the winner list and exports it."""

    def __init__(self):
        self._winners = []

    def add_winner(self, user, prize):
        """Record a winner for a prize and return the Winner."""
        winner = Winner(
            user=user,
            prize=prize,
            winning_order=len(self._winners) + 1,
            won_at=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self):
        """Return all winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes):
        """Return {prize name: [Winner, ...]} ordered by prize level (high to low).

        Within a prize, winners are in winning time order.
        """
        ordered_prizes = sorted(prizes, key=lambda p: -_effective_level(p))  # stable
        result = {}
        for prize in ordered_prizes:
            result[prize.name] = [
                w for w in self._winners if w.prize.name == prize.name
            ]
        return result

    def _sorted_winners(self):
        """All winners ordered by prize level (high to low), then winning order."""
        return sorted(
            self._winners,
            key=lambda w: (-_effective_level(w.prize), w.winning_order),
        )

    def export_to_csv(self, prizes):
        """Export the complete winner list to current_dir/awards_result_YYYYMMDD.txt.

        Each row: Name, Department, Prize name, separated by "\\n" line endings.
        Rows are ordered by prize level (high to low), then by winning time order.
        Returns (success, message).
        """
        stamp = datetime.now().strftime("%Y%m%d")
        path = os.path.join(os.getcwd(), f"awards_result_{stamp}.txt")
        try:
            with open(path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f, lineterminator="\n")
                for winner in self._sorted_winners():
                    writer.writerow([
                        winner.user.name,
                        winner.user.department,
                        winner.prize.name,
                    ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
