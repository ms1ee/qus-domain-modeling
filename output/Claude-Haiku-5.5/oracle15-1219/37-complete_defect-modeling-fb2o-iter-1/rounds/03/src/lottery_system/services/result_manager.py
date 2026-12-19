"""Winner recording, grouping and CSV export."""

from __future__ import annotations

import csv
import datetime
import os
from dataclasses import dataclass, field

from lottery_system.models import Prize, User

EXPORT_HEADER = ["Name", "Department", "Prize"]


@dataclass
class Winner:
    user: User
    prize_name: str
    winning_order: int
    win_time: datetime.datetime = field(default_factory=datetime.datetime.now)


class ResultManager:
    """Keeps the complete winner list for the session."""

    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize | str) -> Winner:
        prize_name = prize if isinstance(prize, str) else prize.name
        winner = Winner(
            user=user,
            prize_name=prize_name,
            winning_order=len(self._winners) + 1,
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        return {
            prize.name: [w for w in self._winners if w.prize_name == prize.name]
            for prize in prizes
        }

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        grouped = self.get_winners_by_prize(prizes)
        ordered: list[Winner] = []
        for prize in prizes:
            ordered.extend(grouped.get(prize.name, []))
        # Winners whose prize is not in the given list are still exported.
        names = {prize.name for prize in prizes}
        ordered.extend(w for w in self._winners if w.prize_name not in names)

        filename = f"awards_result_{datetime.datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(EXPORT_HEADER)
                for winner in ordered:
                    writer.writerow([winner.user.name, winner.user.department, winner.prize_name])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
