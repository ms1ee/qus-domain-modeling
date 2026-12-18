"""Winner recording, summary ordering and CSV-style export."""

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
    winning_time: datetime
    sequence_number: int


def sort_prizes_by_level(prizes) -> list[Prize]:
    """Sort prizes from highest level (First) to lowest; ties keep sequence order."""
    indexed = sorted(enumerate(prizes), key=lambda item: (item[1].level, item[0]))
    return [prize for _, prize in indexed]


class ResultManager:
    """Keeps the winner list and produces ordered summaries and exports."""

    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user, prize) -> Winner:
        """Record a winner for a prize."""
        winner = Winner(
            user=user,
            prize=prize,
            winning_time=datetime.now(),
            sequence_number=len(self._winners) + 1,
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        """Return all winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict:
        """Return winners grouped by prize name, keyed in the given prize order."""
        result: dict[str, list[Winner]] = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            if winner.prize.name in result:
                result[winner.prize.name].append(winner)
        return result

    def get_summary(self, prizes) -> list[Winner]:
        """Winners ordered by prize level (high to low), then winning time order."""
        ordered = sort_prizes_by_level(prizes)
        rank = {prize.name: index for index, prize in enumerate(ordered)}
        winners = [w for w in self._winners if w.prize.name in rank]
        return sorted(winners, key=lambda w: (rank[w.prize.name], w.sequence_number))

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        """Export the complete winner list to current_dir/awards_result_YYYYMMDD.txt."""
        now = datetime.now()
        summary = self.get_summary(prizes)
        if not summary:
            return False, "No winners to export."

        file_path = os.path.join(os.getcwd(), f"awards_result_{now:%Y%m%d}.txt")
        try:
            with open(file_path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for winner in summary:
                    writer.writerow([
                        winner.user.name,
                        winner.user.department,
                        winner.prize.name,
                        winner.winning_time.strftime("%Y-%m-%d %H:%M:%S"),
                    ])
        except OSError as exc:
            return False, f"Export failed: {exc}"

        return True, f"Results successfully exported to {file_path}"
