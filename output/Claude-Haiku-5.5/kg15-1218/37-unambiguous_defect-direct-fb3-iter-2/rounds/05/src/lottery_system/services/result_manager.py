"""Winner records, summaries and CSV-style export."""

from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass
from datetime import date

from lottery_system.models import Prize, User


@dataclass(frozen=True)
class Winner:
    user: User
    prize_name: str
    order: int = 0


def _level_rank(prize_name: str) -> int:
    lowered = prize_name.lower()
    if re.search(r"\bfirst\b", lowered):
        return 1
    if re.search(r"\bsecond\b", lowered):
        return 2
    if re.search(r"\bthird\b", lowered):
        return 3
    return 4


def sort_prizes_by_level(prizes: list[Prize]) -> list[Prize]:
    """Return prizes ordered from high to low level (stable for unknown levels)."""
    return sorted(prizes, key=lambda prize: _level_rank(prize.name))


class ResultManager:
    """Keeps the winner list in real time and produces summaries."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize | str) -> Winner:
        prize_name = prize if isinstance(prize, str) else prize.name
        winner = Winner(user=user, prize_name=prize_name, order=len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize in the given prize order.

        Within each prize, winners are in winning order. Winners whose prize is
        not in the given list are still included, after the given prizes.
        """
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            if prize.name in result:
                continue
            result[prize.name] = [w for w in self._winners if w.prize_name == prize.name]

        extra_names: list[str] = []
        for winner in self._winners:
            if winner.prize_name not in result and winner.prize_name not in extra_names:
                extra_names.append(winner.prize_name)
        for name in extra_names:
            result[name] = [w for w in self._winners if w.prize_name == name]
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        # The exported list always follows the PRD order: prize level high to low,
        # then winning order within each prize, regardless of the caller's order.
        grouped = self.get_winners_by_prize(sort_prizes_by_level(prizes))
        filename = f"awards_result_{date.today():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                for prize_name, winners in grouped.items():
                    for winner in winners:
                        writer.writerow(
                            [winner.user.name, winner.user.department, prize_name]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
