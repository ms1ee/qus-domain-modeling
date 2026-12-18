"""Winner recording, grouping and CSV-style export."""
from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from lottery_system.models import Prize, User

_LEVEL_PATTERN = re.compile(r"\s*(first|second|third)\b", re.IGNORECASE)
_LEVEL_VALUES = {"first": 1, "second": 2, "third": 3}
UNRANKED_LEVEL = 99


def prize_level(prize_name: str) -> int:
    """Derive the prize level from its name prefix (First=1, Second=2, Third=3)."""
    match = _LEVEL_PATTERN.match(prize_name or "")
    if not match:
        return UNRANKED_LEVEL
    return _LEVEL_VALUES[match.group(1).lower()]


def _prize_name(prize: Any) -> str:
    """Accept either a Prize object or a plain prize name."""
    if isinstance(prize, str):
        return prize
    return str(getattr(prize, "name", prize))


def _user_name(user: Any) -> str:
    if isinstance(user, str):
        return user
    return str(getattr(user, "name", user))


def _user_department(user: Any) -> str:
    return str(getattr(user, "department", "") or "")


@dataclass
class Winner:
    """A recorded winning result."""

    user: User
    prize: Prize | str
    draw_order: int  # winning order within the same prize (1-based)

    @property
    def prize_name(self) -> str:
        return _prize_name(self.prize)


class ResultManager:
    """Keeps the complete winner list for the event."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize | str) -> None:
        name = _prize_name(prize)
        same_prize = sum(1 for w in self._winners if w.prize_name == name)
        self._winners.append(Winner(user=user, prize=prize, draw_order=same_prize + 1))

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        result: dict[str, list[Winner]] = {_prize_name(prize): [] for prize in prizes}
        for winner in self._winners:
            if winner.prize_name in result:
                result[winner.prize_name].append(winner)
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        grouped = self.get_winners_by_prize(prizes)
        ordered: list[Winner] = []
        seen_prizes: set[str] = set()
        for prize in prizes:
            name = _prize_name(prize)
            if name in seen_prizes:
                continue
            seen_prizes.add(name)
            ordered.extend(sorted(grouped.get(name, []), key=lambda w: w.draw_order))
        leftovers = [w for w in self._winners if w.prize_name not in seen_prizes]
        ordered.extend(sorted(leftovers, key=lambda w: (w.prize_name, w.draw_order)))

        filename = f"awards_result_{datetime.now().strftime('%Y%m%d')}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(["Name", "Department", "Prize Name"])
                for winner in ordered:
                    writer.writerow(
                        [
                            _user_name(winner.user),
                            _user_department(winner.user),
                            winner.prize_name,
                        ]
                    )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
