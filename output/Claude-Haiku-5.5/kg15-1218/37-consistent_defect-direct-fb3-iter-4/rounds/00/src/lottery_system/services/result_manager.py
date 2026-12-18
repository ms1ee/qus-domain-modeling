"""Winner recording, grouping and CSV export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User, sort_prizes_by_level


@dataclass(frozen=True)
class Winner:
    """A single winning record."""

    user: User
    prize_name: str
    win_order: int
    won_at: datetime


class ResultManager:
    """Keeps the complete winner list for the event."""

    CSV_HEADER = ["Name", "Department", "Prize Name", "Winning Time"]

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize | str) -> Winner:
        prize_name = prize.name if isinstance(prize, Prize) else str(prize)
        winner = Winner(
            user=user,
            prize_name=prize_name,
            win_order=len(self._winners) + 1,
            won_at=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Map each prize name to its winners in winning-time order."""
        return {
            prize.name: [w for w in self._winners if w.prize_name == prize.name]
            for prize in prizes
        }

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list to current_dir/awards_result_YYYYMMDD.txt as CSV.

        Order: prize level from high to low, then winning order within each prize.
        """
        if not self._winners:
            return False, "No winners to export."

        ordered_prizes = sort_prizes_by_level(prizes)
        by_prize = self.get_winners_by_prize(ordered_prizes)

        rows: list[list[str]] = []
        for prize in ordered_prizes:
            for winner in by_prize.get(prize.name, []):
                rows.append(self._to_row(winner))

        known = {prize.name for prize in ordered_prizes}
        for winner in self._winners:
            if winner.prize_name not in known:
                rows.append(self._to_row(winner))

        filename = os.path.join(
            os.getcwd(), f"awards_result_{datetime.now():%Y%m%d}.txt"
        )
        try:
            with open(filename, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(self.CSV_HEADER)
                writer.writerows(rows)
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {filename}"

    @staticmethod
    def _to_row(winner: Winner) -> list[str]:
        return [
            winner.user.name,
            winner.user.department,
            winner.prize_name,
            winner.won_at.strftime("%Y-%m-%d %H:%M:%S"),
        ]
