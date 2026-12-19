"""Winner recording, grouping and CSV export."""

import csv
import datetime
import os
from dataclasses import dataclass

from lottery_system.models import Prize, User


@dataclass(frozen=True)
class Winner:
    """A winning record."""

    user: User
    prize_name: str


class ResultManager:
    """Stores winners and exports results."""

    HEADER = ["Name", "Department", "Prize"]

    def __init__(self):
        self._winners: list[Winner] = []
        self._winner_names: set[str] = set()

    def add_winner(self, user: User, prize: Prize) -> bool:
        """Record a winner. Returns False if this person already won."""
        if user.name in self._winner_names:
            return False
        self._winners.append(Winner(user, prize.name))
        self._winner_names.add(user.name)
        return True

    def get_all_winners(self) -> list[Winner]:
        """All winners in the order they were drawn."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict[str, list[Winner]]:
        """Group winners by prize name, preserving the given prize order."""
        result: dict[str, list[Winner]] = {p.name: [] for p in prizes}
        for winner in self._winners:
            if winner.prize_name in result:
                result[winner.prize_name].append(winner)
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        """Export the complete winner list to ./awards_result_YYYYMMDD.txt in CSV format.

        A header row is written first. Winners are grouped by prize in the given
        prize sequence; within a prize, rows follow the draw order.
        """
        prize_list = list(prizes)
        order = {p.name: i for i, p in enumerate(prize_list)}
        ordered = sorted(
            enumerate(self._winners),
            key=lambda item: (order.get(item[1].prize_name, len(order)), item[0]),
        )

        date_str = datetime.date.today().strftime("%Y%m%d")
        path = os.path.join(os.getcwd(), f"awards_result_{date_str}.txt")
        try:
            with open(path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f, lineterminator="\n")
                writer.writerow(self.HEADER)
                for _, winner in ordered:
                    writer.writerow([winner.user.name, winner.user.department, winner.prize_name])
        except OSError as e:
            return False, f"Export failed: {e}"

        count = len(self._winners)
        return True, f"Result successfully exported to {path} ({count} winner(s))"
