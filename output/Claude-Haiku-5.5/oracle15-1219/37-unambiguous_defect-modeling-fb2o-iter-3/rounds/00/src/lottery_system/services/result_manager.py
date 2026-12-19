"""Winner recording, ordering, summary and CSV export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


ORDINAL_WORDS: dict[str, int] = {
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
    "sixth": 6,
    "seventh": 7,
    "eighth": 8,
    "ninth": 9,
    "tenth": 10,
}
UNRANKED_LEVEL = 99


def prize_level(prize_name: str) -> int:
    """Smaller number = higher prize level (First Prize -> 1, Second -> 2, ...)."""
    words = prize_name.casefold().replace("-", " ").split()
    for word in words:
        if word in ORDINAL_WORDS:
            return ORDINAL_WORDS[word]
    return UNRANKED_LEVEL


def sort_prizes_by_level(prizes: list[Prize]) -> list[Prize]:
    # sorted() is stable, so unranked prizes keep their configured sequence.
    return sorted(prizes, key=lambda prize: prize_level(prize.name))


@dataclass
class Winner:
    user: User
    prize: Prize
    draw_order: int

    @property
    def prize_name(self) -> str:
        return self.prize.name


class ResultManager:
    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(user=user, prize=prize, draw_order=len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        result: dict[str, list[Winner]] = {}
        for prize in sort_prizes_by_level(prizes):
            if prize.name in result:
                continue
            winners = [w for w in self._winners if w.prize.name == prize.name]
            winners.sort(key=lambda w: w.draw_order)
            result[prize.name] = winners
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        winners_map = self.get_winners_by_prize(prizes)
        rows = [winner for winners in winners_map.values() for winner in winners]
        if not rows:
            return False, "No winners to export."

        file_name = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), file_name)
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Prize Name", "Name", "Department", "Draw Order"])
                for winner in rows:
                    writer.writerow(
                        [
                            winner.prize_name,
                            winner.user.name,
                            winner.user.department,
                            winner.draw_order,
                        ]
                    )
        except OSError as exc:
            return False, f"Export failed: {exc}"

        return True, f"Winner list successfully exported to {path}"
