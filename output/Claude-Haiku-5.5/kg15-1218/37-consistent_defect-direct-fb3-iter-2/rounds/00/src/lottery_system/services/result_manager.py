"""Winner recording, ordering, summary and CSV-style export."""

import csv
import datetime
import os
import re
from dataclasses import dataclass

from lottery_system.models import Prize, User

_LEVEL_PATTERN = re.compile(r"^\s*(first|second|third)\b", re.IGNORECASE)
_LEVEL_RANK = {"first": 1, "second": 2, "third": 3}
_UNRANKED = 99


@dataclass
class Winner:
    user: User
    prize_name: str
    order: int
    timestamp: datetime.datetime


def prize_level_rank(prize_name: str) -> int:
    """Lower rank means higher level (First < Second < Third < others)."""
    match = _LEVEL_PATTERN.match(prize_name or "")
    if match:
        return _LEVEL_RANK[match.group(1).lower()]
    return _UNRANKED


def sort_prizes_by_level(prizes) -> list:
    """Prizes sorted by level high to low; unranked prizes keep their sequence."""
    indexed = list(enumerate(prizes))
    indexed.sort(key=lambda item: (prize_level_rank(item[1].name), item[0]))
    return [prize for _, prize in indexed]


class ResultManager:
    def __init__(self):
        self._winners: list[Winner] = []
        self._counter = 0

    def add_winner(self, user: User, prize) -> Winner:
        self._counter += 1
        prize_name = getattr(prize, "name", prize)
        winner = Winner(user, prize_name, self._counter, datetime.datetime.now())
        self._winners.append(winner)
        return winner

    def get_winners_by_prize(self, prizes) -> dict:
        """Keys follow prize level high to low; winners follow winning order."""
        result: dict[str, list[Winner]] = {}
        for prize in sort_prizes_by_level(prizes):
            name = getattr(prize, "name", prize)
            winners = [w for w in self._winners if w.prize_name == name]
            winners.sort(key=lambda w: w.order)
            result[name] = winners
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        today = datetime.date.today()
        path = os.path.join(os.getcwd(), f"awards_result_{today:%Y%m%d}.txt")
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for prize_name, winners in self.get_winners_by_prize(prizes).items():
                    for winner in winners:
                        writer.writerow([
                            winner.user.name,
                            winner.user.department,
                            prize_name,
                            winner.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                        ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
