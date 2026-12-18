"""Winner recording, grouping and CSV export."""
from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.constants import CSV_HEADER, RESULT_FILE_PREFIX
from lottery_system.models import Prize, User


@dataclass
class Winner:
    """A winning record."""
    user: User
    prize: Prize
    draw_order: int = 0

    @property
    def prize_name(self) -> str:
        return self.prize.name


class ResultManager:
    """Keeps the real-time winner list and exports it."""

    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        if any(w.user.name == user.name for w in self._winners):
            raise ValueError(f"{user.name} has already won a prize.")
        winner = Winner(user=user, prize=prize, draw_order=len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict:
        grouped: dict[str, list[Winner]] = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            if winner.prize.name in grouped:
                grouped[winner.prize.name].append(winner)
        return grouped

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        file_name = f"{RESULT_FILE_PREFIX}{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), file_name)

        # Order rows by the prize sequence; keep any winner whose prize is not listed.
        grouped = self.get_winners_by_prize(prizes)
        ordered: list[Winner] = []
        for prize in prizes:
            ordered.extend(grouped.get(prize.name, []))
        listed = {prize.name for prize in prizes}
        ordered.extend(w for w in self._winners if w.prize.name not in listed)

        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(CSV_HEADER)
                for winner in ordered:
                    writer.writerow([winner.user.name, winner.user.department, winner.prize.name])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
