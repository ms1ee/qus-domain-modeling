"""Winner recording, grouping and CSV export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


@dataclass
class Winner:
    """A single winning record."""

    user: User
    prize: Prize
    order: int
    time: datetime


class ResultManager:
    """Keeps the winner list and produces summaries and exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner. Raises ValueError if the person has already won."""
        key = user.name.strip().casefold()
        if any(w.user.name.strip().casefold() == key for w in self._winners):
            raise ValueError(f"{user.name} has already won a prize.")
        winner = Winner(
            user=user,
            prize=prize,
            order=len(self._winners) + 1,
            time=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        """Return all winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Return winners grouped by prize name, each list in winning order."""
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            result[prize.name] = sorted(
                (w for w in self._winners if w.prize.name == prize.name),
                key=lambda w: w.order,
            )
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list to awards_result_YYYYMMDD.txt in the current directory.

        Rows are ordered by prize level (high to low), then by prize sequence,
        then by winning order.
        """
        index_by_name = {p.name: i for i, p in enumerate(prizes)}
        rows = []
        for winner in self._winners:
            index = index_by_name.get(winner.prize.name, len(prizes))
            rows.append((winner.prize.level, index, winner.order, winner))
        rows.sort(key=lambda row: (row[0], row[1], row[2]))

        date_text = datetime.now().strftime("%Y%m%d")
        path = os.path.join(os.getcwd(), f"awards_result_{date_text}.txt")
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for _, _, _, winner in rows:
                    writer.writerow([
                        winner.user.name,
                        winner.user.department,
                        winner.prize.name,
                        winner.time.strftime("%Y-%m-%d %H:%M:%S"),
                    ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
