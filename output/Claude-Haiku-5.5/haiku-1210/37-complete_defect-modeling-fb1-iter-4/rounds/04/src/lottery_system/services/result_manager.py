"""Winner recording, grouping and CSV export."""
import csv
import os
from dataclasses import dataclass, field
from datetime import datetime, date

from lottery_system.models import Prize, User


@dataclass
class Winner:
    """A winning record. `user` is the winning participant."""
    user: User | None = None
    prize: Prize | None = None
    winning_order: int = 0
    announced_at: datetime = field(default_factory=datetime.now)


class ResultManager:
    """Stores winners in winning order and exports them."""

    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner for a prize. Returns the created Winner."""
        winner = Winner(user=user, prize=prize, winning_order=len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        """All winners in winning order."""
        return sorted(self._winners, key=lambda w: w.winning_order)

    def get_winners_by_prize(self, prizes) -> dict[str, list[Winner]]:
        """Group winners by prize name, following the order of the given prizes."""
        grouped: dict[str, list[Winner]] = {}
        for prize in prizes:
            grouped[prize.name] = [
                w for w in self.get_all_winners()
                if w.prize is not None and w.prize.name == prize.name
            ]
        return grouped

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        """Export the complete winner list to current_dir/awards_result_YYYYMMDD.txt in CSV format."""
        filename = f"awards_result_{date.today():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize"])
                for winner in self.get_all_winners():
                    prize_name = winner.prize.name if winner.prize is not None else ""
                    writer.writerow([winner.user.name, winner.user.department, prize_name])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Result successfully exported to {path}"
