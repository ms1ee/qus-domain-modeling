"""Winner recording, grouping and CSV-style export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


def _prize_name(prize) -> str:
    """Accept either a Prize object or a plain prize name."""
    if isinstance(prize, str):
        return prize.strip()
    return str(getattr(prize, "name", prize)).strip()


@dataclass
class Winner:
    user: User
    prize_name: str = ""
    winning_order: int = 0


class ResultManager:
    """Keeps the real-time winner list and exports it."""

    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize | str) -> Winner:
        winner = Winner(
            user=user,
            prize_name=_prize_name(prize),
            winning_order=len(self._winners) + 1,
        )
        self._winners.append(winner)
        return winner

    def get_winners_by_prize(self, prizes: list[Prize | str]) -> dict[str, list[Winner]]:
        names = [_prize_name(p) for p in prizes]
        result: dict[str, list[Winner]] = {name: [] for name in names}
        for winner in self._winners:
            if winner.prize_name in result:
                result[winner.prize_name].append(winner)
        return result

    def export_to_csv(self, prizes: list[Prize | str]) -> tuple[bool, str]:
        valid_names = {_prize_name(p) for p in prizes}
        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f, lineterminator="\n")
                writer.writerow(["Name", "Department", "Prize"])
                for winner in sorted(self._winners, key=lambda w: w.winning_order):
                    if winner.prize_name not in valid_names:
                        continue
                    writer.writerow([winner.user.name, winner.user.department, winner.prize_name])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
