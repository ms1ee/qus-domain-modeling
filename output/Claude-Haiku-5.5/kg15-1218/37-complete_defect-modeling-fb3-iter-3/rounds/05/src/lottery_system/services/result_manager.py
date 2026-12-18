"""Winner recording, grouping and CSV-style result export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.constants import same_text
from lottery_system.models import User


def _prize_name(prize) -> str:
    """Return the name of a prize given either a Prize object or a plain name."""
    if isinstance(prize, str):
        return prize
    name = getattr(prize, "name", None)
    if name is not None:
        return str(name)
    return str(prize)


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize: object  # Prize object (or prize name string)
    winning_order: int
    won_at: datetime

    @property
    def prize_name(self) -> str:
        return _prize_name(self.prize)


class ResultManager:
    """Keeps the winner list of a lottery session."""

    def __init__(self):
        self._winners: list[Winner] = []
        self._order: int = 0

    @property
    def winners(self) -> list[Winner]:
        return list(self._winners)

    def add_winner(self, user: User, prize) -> Winner:
        """Record a winner. Raises ValueError if the person already won."""
        if any(same_text(w.user.name, user.name) for w in self._winners):
            raise ValueError(f"{user.name} has already won a prize.")
        self._order += 1
        winner = Winner(user=user, prize=prize, winning_order=self._order, won_at=datetime.now())
        self._winners.append(winner)
        return winner

    def get_winners_by_prize(self, prizes) -> dict[str, list[Winner]]:
        """Group winners by prize name, following the given prize order."""
        result: dict[str, list[Winner]] = {_prize_name(prize): [] for prize in prizes}
        for winner in self._winners:
            result.setdefault(winner.prize_name, []).append(winner)
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        """Export the complete winner list to current_dir/awards_result_YYYYMMDD.txt as CSV.

        Header row: Name,Department,Prize. Winners are grouped by prize in the
        given prize sequence, and ordered by winning order within each prize.
        Lines are terminated with '\\n'.
        """
        now = datetime.now()
        path = os.path.join(os.getcwd(), f"awards_result_{now:%Y%m%d}.txt")
        grouped = self.get_winners_by_prize(prizes)
        try:
            with open(path, "w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh, lineterminator="\n")
                writer.writerow(["Name", "Department", "Prize"])
                for prize_name, winners in grouped.items():
                    for winner in sorted(winners, key=lambda w: w.winning_order):
                        writer.writerow([winner.user.name, winner.user.department, prize_name])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
