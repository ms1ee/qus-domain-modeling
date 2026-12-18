"""Winner recording, grouping and CSV-style export."""
from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime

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


@dataclass
class Winner:
    """A recorded winning result."""

    user: User
    prize: Prize
    draw_order: int  # winning order within the same prize (1-based)


class ResultManager:
    """Keeps the complete winner list for the event."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> None:
        same_prize = sum(1 for w in self._winners if w.prize.name == prize.name)
        self._winners.append(Winner(user=user, prize=prize, draw_order=same_prize + 1))

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        result: dict[str, list[Winner]] = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            if winner.prize.name in result:
                result[winner.prize.name].append(winner)
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        ordered = sorted(prizes, key=lambda p: prize_level(p.name))
        grouped = self.get_winners_by_prize(ordered)
        filename = f"awards_result_{datetime.now().strftime('%Y%m%d')}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(
                    ["Prize Level", "Prize Name", "Winner Name", "Department", "Draw Order"]
                )
                for prize in ordered:
                    level = prize_level(prize.name)
                    level_text = str(level) if level != UNRANKED_LEVEL else "Unranked"
                    for index, winner in enumerate(grouped.get(prize.name, []), start=1):
                        writer.writerow(
                            [
                                level_text,
                                prize.name,
                                winner.user.name,
                                winner.user.department,
                                index,
                            ]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
