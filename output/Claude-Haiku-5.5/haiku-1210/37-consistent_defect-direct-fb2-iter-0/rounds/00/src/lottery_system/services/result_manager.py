"""Winner recording, summaries and CSV export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"

_LEVEL_KEYWORDS = (("first", 1), ("second", 2), ("third", 3))


def prize_level(name: str) -> int:
    """Rank a prize by its level keyword (lower value = higher prize).

    Unranked prizes get a large value and keep their addition order.
    """
    lowered = name.casefold()
    for keyword, level in _LEVEL_KEYWORDS:
        if keyword in lowered:
            return level
    return 99


@dataclass(frozen=True)
class Winner:
    """A winning record."""

    user: User
    prize_name: str
    winning_time: datetime
    sequence: int


class ResultManager:
    """Keeps the complete winner list for the lottery."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        prize_name = getattr(prize, "name", prize)
        winner = Winner(
            user=user,
            prize_name=str(prize_name),
            winning_time=datetime.now(),
            sequence=len(self._winners) + 1,
        )
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict:
        """Map prize name to its winners.

        Prizes are ordered from highest to lowest level; ties keep the
        addition order. Winners within a prize are in winning order.
        """
        ordered = sorted(
            enumerate(prizes),
            key=lambda item: (prize_level(item[1].name), item[0]),
        )
        result: dict[str, list[Winner]] = {}
        for _, prize in ordered:
            result[prize.name] = [
                w for w in self._winners if w.prize_name == prize.name
            ]
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        """Export the winner list to current_dir/awards_result_YYYYMMDD.txt."""
        now = datetime.now()
        path = os.path.join(os.getcwd(), f"awards_result_{now:%Y%m%d}.txt")
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for prize_name, winners in self.get_winners_by_prize(prizes).items():
                    for winner in winners:
                        writer.writerow(
                            [
                                winner.user.name,
                                winner.user.department,
                                prize_name,
                                winner.winning_time.strftime(TIME_FORMAT),
                            ]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
