"""Winner recording, summary ordering and CSV/txt export."""

import csv
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from lottery_system.models import Prize, User

_LEVEL_WORDS = {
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
_UNRANKED = 10**6


@dataclass
class Winner:
    user: User
    prize_name: str
    order: int
    won_at: str


def _level_rank(prize_name: str) -> int:
    lowered = prize_name.casefold()
    for word, rank in _LEVEL_WORDS.items():
        if re.search(rf"\b{word}\b", lowered):
            return rank
    match = re.search(r"\b(\d+)(?:st|nd|rd|th)\b", lowered)
    if match:
        return int(match.group(1))
    return _UNRANKED


def sort_prizes_by_level(prizes: list[Prize]) -> list[Prize]:
    """Order prizes from highest to lowest level (ties keep configured order)."""
    indexed = list(enumerate(prizes))
    indexed.sort(key=lambda item: (_level_rank(item[1].name), item[0]))
    return [prize for _, prize in indexed]


class ResultManager:
    """Keeps the winner list and produces summaries and exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize | str) -> Winner:
        prize_name = prize if isinstance(prize, str) else prize.name
        winner = Winner(
            user=user,
            prize_name=prize_name,
            order=len(self._winners) + 1,
            won_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Prize level high to low; within a prize, winning time order."""
        result: dict[str, list[Winner]] = {}
        for prize in sort_prizes_by_level(prizes):
            matches = [w for w in self._winners if w.prize_name == prize.name]
            matches.sort(key=lambda w: w.order)
            result[prize.name] = matches
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        if not self._winners:
            return False, "No winners to export."
        grouped = self.get_winners_by_prize(prizes)
        path = Path.cwd() / f"awards_result_{datetime.now():%Y%m%d}.txt"
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for prize_name, winners in grouped.items():
                    for winner in winners:
                        writer.writerow(
                            [
                                winner.user.name,
                                winner.user.department,
                                prize_name,
                                winner.won_at,
                            ]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
