"""Winner recording, grouping and CSV-style export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


@dataclass(frozen=True)
class Winner:
    user: User
    prize: Prize
    order: int


class ResultManager:
    """Keeps the winner list in winning order."""

    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(user, prize, len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict:
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            result[prize.name] = [w for w in self._winners if w.prize.name == prize.name]
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        if not self._winners:
            return False, "No winners to export."
        path = os.path.join(os.getcwd(), f"awards_result_{datetime.now():%Y%m%d}.txt")

        # Group winners by prize in lottery sequence, preserving winning order within each prize.
        grouped = self.get_winners_by_prize(prizes)
        ordered: list[Winner] = []
        for prize in prizes:
            ordered.extend(grouped.get(prize.name, []))
        # Include any winners whose prize was not in the supplied list.
        listed = {id(w) for w in ordered}
        ordered.extend(w for w in self._winners if id(w) not in listed)

        try:
            with open(path, "w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh, lineterminator="\n")
                writer.writerow(["Name", "Department", "Prize Name"])
                for winner in ordered:
                    writer.writerow([winner.user.name, winner.user.department, winner.prize.name])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
