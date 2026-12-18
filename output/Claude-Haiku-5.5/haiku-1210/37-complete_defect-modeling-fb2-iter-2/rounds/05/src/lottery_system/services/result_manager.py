"""Winner recording, grouping and CSV export."""
from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.constants import CSV_HEADER, RESULT_FILE_PREFIX
from lottery_system.models import Prize, User


def _prize_name(prize) -> str:
    """Accept either a Prize object or a plain prize name string."""
    if isinstance(prize, str):
        return prize
    return str(getattr(prize, "name", prize))


def _user_fields(user) -> tuple[str, str]:
    """Return (name, department) for a User-like object or a (name, department) pair."""
    if isinstance(user, (tuple, list)):
        return str(user[0]), str(user[1])
    return str(getattr(user, "name", "")), str(getattr(user, "department", ""))


@dataclass
class Winner:
    """A winning record."""
    user: User
    prize: Prize
    draw_order: int = 0

    @property
    def prize_name(self) -> str:
        return _prize_name(self.prize)


class ResultManager:
    """Keeps the real-time winner list and exports it."""

    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        user_name, _ = _user_fields(user)
        if any(_user_fields(w.user)[0] == user_name for w in self._winners):
            raise ValueError(f"{user_name} has already won a prize.")
        winner = Winner(user=user, prize=prize, draw_order=len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict:
        grouped: dict[str, list[Winner]] = {_prize_name(p): [] for p in prizes}
        for winner in self._winners:
            key = winner.prize_name
            if key in grouped:
                grouped[key].append(winner)
        return grouped

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        file_name = f"{RESULT_FILE_PREFIX}{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), file_name)

        # Order rows by the prize sequence; keep any winner whose prize is not listed.
        grouped = self.get_winners_by_prize(prizes)
        ordered: list[Winner] = []
        for prize in prizes:
            ordered.extend(grouped.get(_prize_name(prize), []))
        listed = {_prize_name(p) for p in prizes}
        ordered.extend(w for w in self._winners if w.prize_name not in listed)

        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(CSV_HEADER)
                for winner in ordered:
                    name, dept = _user_fields(winner.user)
                    writer.writerow([name, dept, winner.prize_name])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
