"""Winner recording, grouping and CSV export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User

EXPORT_HEADER = ["Name", "Department", "Prize Name"]


@dataclass(frozen=True)
class Winner:
    """A winning participant and the prize they won."""

    user: User
    prize_name: str


class ResultManager:
    """Stores winners and produces result summaries and exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> None:
        """Record a winner for a prize."""
        self._winners.append(Winner(user=user, prize_name=prize.name))

    def get_all_winners(self) -> list[Winner]:
        """Return all winners in the order they were recorded."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name, following the given prize order."""
        return {
            prize.name: [w for w in self._winners if w.prize_name == prize.name]
            for prize in prizes
        }

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the complete winner list to awards_result_YYYYMMDD.txt in the
        current directory.

        Rows are grouped by prize in the configured prize order, with a header
        row (Name,Department,Prize Name). Winners of prizes that are no longer
        configured are appended at the end. The csv module handles escaping.
        """
        grouped = self.get_winners_by_prize(prizes)
        rows: list[Winner] = []
        for prize in prizes:
            rows.extend(grouped.get(prize.name, []))
        known = {prize.name for prize in prizes}
        rows.extend(w for w in self._winners if w.prize_name not in known)

        file_name = f"awards_result_{datetime.now().strftime('%Y%m%d')}.txt"
        path = os.path.join(os.getcwd(), file_name)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(EXPORT_HEADER)
                for winner in rows:
                    writer.writerow([winner.user.name, winner.user.department, winner.prize_name])
        except OSError as exc:
            return False, f"Export failed: {exc}"

        return True, f"Winner list successfully exported to {path}"
