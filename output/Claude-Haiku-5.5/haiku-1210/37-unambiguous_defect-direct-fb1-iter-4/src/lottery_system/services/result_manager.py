"""Winner recording, grouping and CSV-style export."""
from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User, sort_prizes_by_level


@dataclass
class Winner:
    user: User
    prize_name: str
    order: int = 0  # global winning sequence number


def _prize_name_of(prize) -> str:
    return prize.name if isinstance(prize, Prize) else str(prize)


class ResultManager:
    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(user=user, prize_name=_prize_name_of(prize), order=len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict[str, list[Winner]]:
        """Map each prize name (in the given order) to its winners in winning-time order.

        Accepts Prize objects or prize names.
        """
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            name = _prize_name_of(prize)
            result[name] = [w for w in self._winners if w.prize_name == name]
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        try:
            ordered = sort_prizes_by_level(prizes)
            by_prize = self.get_winners_by_prize(ordered)
            filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
            path = os.path.join(os.getcwd(), filename)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Prize", "Name", "Department", "Winning Order"])
                for prize in ordered:
                    for position, winner in enumerate(by_prize.get(prize.name, []), start=1):
                        writer.writerow(
                            [prize.name, winner.user.name, winner.user.department, position]
                        )
            return True, f"Results successfully exported to {path}"
        except OSError as exc:
            return False, f"Export failed: {exc}"
