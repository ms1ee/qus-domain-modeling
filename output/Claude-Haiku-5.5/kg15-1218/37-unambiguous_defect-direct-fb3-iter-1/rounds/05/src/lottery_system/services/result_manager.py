"""Winner recording, summary and CSV export."""

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize_name: str


_LEVEL_WORDS = ["first", "second", "third", "fourth", "fifth"]
_LEVEL_PATTERN = re.compile(r"\b(first|second|third|fourth|fifth)\b", re.IGNORECASE)


def prize_level_rank(prize_name: str) -> int:
    """Lower rank = higher prize level. Non-ranked prizes come last."""
    match = _LEVEL_PATTERN.search(prize_name)
    if match:
        return _LEVEL_WORDS.index(match.group(1).lower()) + 1
    return 99


def sort_prizes_by_level(prizes: list[Prize]) -> list[Prize]:
    """Sort prizes from high to low level; stable for equal levels."""
    return sorted(prizes, key=lambda p: prize_level_rank(p.name))


class ResultManager:
    """Keeps winners per prize and exports them."""

    def __init__(self) -> None:
        self._winners: dict[str, list[Winner]] = {}

    def add_winner(self, user: User, prize: Prize) -> None:
        prize_name = prize.name if isinstance(prize, Prize) else str(prize)
        self._winners.setdefault(prize_name, []).append(Winner(user, prize_name))

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        return {p.name: list(self._winners.get(p.name, [])) for p in prizes}

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        ordered = sort_prizes_by_level(prizes)
        grouped = self.get_winners_by_prize(ordered)
        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f, lineterminator="\n")
                writer.writerow(["Prize Name", "Name", "Department", "Winning Order"])
                for prize in ordered:
                    for order, winner in enumerate(grouped.get(prize.name, []), start=1):
                        writer.writerow(
                            [prize.name, winner.user.name, winner.user.department, order]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
