"""Winner tracking, grouping and CSV-formatted export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from lottery_system.config import EXPORT_PREFIX
from lottery_system.models import Prize, User


def _name_of(obj: Any) -> str:
    """Return the name of a Prize/User-like object, or the value itself if it is a string."""
    if isinstance(obj, str):
        return obj
    return str(getattr(obj, "name", obj))


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize: Prize
    winning_order: int


class ResultManager:
    """Keeps the winner list in winning order and exports it."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(user=user, prize=prize, winning_order=len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            prize_name = _name_of(prize)
            result[prize_name] = [
                w for w in self._winners if _name_of(w.prize) == prize_name
            ]
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the complete winner list (in winning order) as CSV content
        into current_dir/awards_result_YYYYMMDD.txt."""
        date_text = datetime.now().strftime("%Y%m%d")
        path = os.path.join(os.getcwd(), f"{EXPORT_PREFIX}{date_text}.txt")
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(["Name", "Department", "Prize Name"])
                for winner in sorted(self._winners, key=lambda w: w.winning_order):
                    writer.writerow(
                        [
                            _name_of(winner.user),
                            str(getattr(winner.user, "department", "")),
                            _name_of(winner.prize),
                        ]
                    )
        except (OSError, TypeError, AttributeError) as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
