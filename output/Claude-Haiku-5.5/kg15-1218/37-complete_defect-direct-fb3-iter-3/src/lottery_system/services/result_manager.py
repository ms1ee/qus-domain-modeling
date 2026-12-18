"""Winner recording, grouping and CSV export."""

from __future__ import annotations

import csv
import datetime
import os
from dataclasses import dataclass

from lottery_system.models import Prize, User


@dataclass(frozen=True)
class Winner:
    """A winning record: who won which prize."""

    user: User
    prize_name: str


def _prize_name_of(prize: object) -> str:
    """Accept a Prize object or a plain prize name."""
    if isinstance(prize, Prize):
        return prize.name
    name = getattr(prize, "name", None)
    if isinstance(name, str):
        return name
    return str(prize)


class ResultManager:
    """Keeps the winner records and exports them."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize | str) -> None:
        """Record a winner for a prize."""
        self._winners.append(Winner(user, _prize_name_of(prize)))

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name, following the given prize list."""
        grouped: dict[str, list[Winner]] = {}
        for prize in prizes:
            name = _prize_name_of(prize)
            grouped[name] = [w for w in self._winners if w.prize_name == name]
        return grouped

    def export_to_csv(self, prizes: list[Prize] | None = None) -> tuple[bool, str]:
        """Export the winner list to current_dir/awards_result_YYYYMMDD.txt (CSV format).

        Each row is: name,department,prize name. Rows are written in winning order
        (the order in which winners were recorded). If prizes are given, only winners
        of those prizes are exported; otherwise all winners are exported.
        """
        filename = f"awards_result_{datetime.date.today():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        allowed = {_prize_name_of(prize) for prize in prizes} if prizes else None
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                for winner in self._winners:
                    if allowed is None or winner.prize_name in allowed:
                        writer.writerow(
                            [winner.user.name, winner.user.department, winner.prize_name]
                        )
        except Exception as exc:  # report any write problem instead of raising
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
