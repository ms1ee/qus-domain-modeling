"""Winner recording, grouping and CSV export."""

from __future__ import annotations

import csv
import datetime
import io
import os
from dataclasses import dataclass

from lottery_system.models import Prize, User, sort_prizes_by_level


@dataclass
class Winner:
    """A person who won a specific prize."""

    user: User
    prize: Prize


class ResultManager:
    """Stores winners in winning order and produces summaries and exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> None:
        """Record a winner in winning-time order."""
        self._winners.append(Winner(user=user, prize=prize))

    def get_winners(self) -> list[Winner]:
        """Return all winners in winning-time order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name, keeping the order of the given prizes.

        Within each prize, winners are in winning-time order.
        """
        grouped: dict[str, list[Winner]] = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            if winner.prize.name in grouped:
                grouped[winner.prize.name].append(winner)
        return grouped

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list to current_dir/awards_result_YYYYMMDD.txt in CSV format."""
        ordered = sort_prizes_by_level(prizes)
        grouped = self.get_winners_by_prize(ordered)
        date_text = datetime.date.today().strftime("%Y%m%d")
        path = os.path.join(os.getcwd(), f"awards_result_{date_text}.txt")

        try:
            buffer = io.StringIO()
            writer = csv.writer(buffer)
            writer.writerow(["Prize Name", "Winning Order", "Winner Name", "Department"])
            for prize in ordered:
                for order, winner in enumerate(grouped.get(prize.name, []), start=1):
                    writer.writerow(
                        [prize.name, order, winner.user.name, winner.user.department]
                    )
            with open(path, "w", encoding="utf-8", newline="") as handle:
                handle.write(buffer.getvalue())
        except OSError as exc:
            return False, f"Export failed: {exc}"

        return True, f"Winner list successfully exported to {path}"
