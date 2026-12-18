"""Winner recording, grouped summaries and CSV/txt export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import User

CSV_HEADER = ["Name", "Department", "Prize Name", "Winning Time"]


@dataclass
class Winner:
    """A single winning record."""

    user: User
    prize_name: str
    order: int
    timestamp: str


def prize_level_rank(prize_name: str) -> int:
    """Lower rank means higher prize level. Unknown levels rank last."""
    lowered = prize_name.lower()
    if "first" in lowered:
        return 1
    if "second" in lowered:
        return 2
    if "third" in lowered:
        return 3
    return 99


class ResultManager:
    """Keeps the winner list in real time and produces summaries/exports."""

    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize) -> None:
        """Record a winner for a prize (Prize object or prize name)."""
        prize_name = prize if isinstance(prize, str) else prize.name
        self._winners.append(
            Winner(
                user=user,
                prize_name=prize_name,
                order=len(self._winners) + 1,
                timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            )
        )

    def get_all_winners(self) -> list[Winner]:
        """Return all winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict:
        """Group winners by prize name, ordered by prize level (high to low).

        Within the same prize, winners are in winning time order.
        """
        ordered_prizes = sorted(
            enumerate(prizes),
            key=lambda item: (prize_level_rank(item[1].name), item[0]),
        )
        result: dict[str, list[Winner]] = {}
        for _, prize in ordered_prizes:
            winners = [w for w in self._winners if w.prize_name == prize.name]
            winners.sort(key=lambda w: w.order)
            result[prize.name] = winners
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        """Export the winner list to awards_result_YYYYMMDD.txt in the current directory."""
        if not self._winners:
            return False, "No winners to export."

        grouped = self.get_winners_by_prize(prizes)
        filename = f"awards_result_{datetime.now().strftime('%Y%m%d')}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(CSV_HEADER)
                for prize_name, winners in grouped.items():
                    for winner in winners:
                        writer.writerow(
                            [
                                winner.user.name,
                                winner.user.department,
                                prize_name,
                                winner.timestamp,
                            ]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
