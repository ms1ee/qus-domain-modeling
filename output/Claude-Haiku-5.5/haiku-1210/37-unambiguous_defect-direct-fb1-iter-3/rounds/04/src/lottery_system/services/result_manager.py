"""Winner recording, grouping and CSV export."""

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User

_ORDINAL_RANKS = {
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
_ORDINAL_RE = re.compile(
    r"\b(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\b",
    re.IGNORECASE,
)


def prize_level_rank(prize_name: str, index: int = 0) -> int:
    """Return a sort key where smaller means higher prize level.

    Names containing an ordinal ("First Prize", "Third Prize", ...) are ranked
    by that ordinal. Other prizes come after ordinal prizes, in configured order.
    """
    match = _ORDINAL_RE.search(prize_name)
    if match:
        return _ORDINAL_RANKS[match.group(1).lower()]
    return 1000 + index


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize: Prize | str | None = None
    prize_name: str = ""
    order: int = 0  # global winning time order, 1-based

    def __post_init__(self) -> None:
        if isinstance(self.prize, Prize):
            if not self.prize_name:
                self.prize_name = self.prize.name
        elif isinstance(self.prize, str):
            if not self.prize_name:
                self.prize_name = self.prize
            self.prize = None


class ResultManager:
    """Keeps the winner list and produces summaries and exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    @property
    def winners(self) -> list[Winner]:
        return list(self._winners)

    def add_winner(self, user: User, prize: Prize | str) -> Winner:
        if isinstance(prize, Prize):
            winner = Winner(
                user=user,
                prize=prize,
                prize_name=prize.name,
                order=len(self._winners) + 1,
            )
        else:
            winner = Winner(
                user=user,
                prize_name=str(prize),
                order=len(self._winners) + 1,
            )
        self._winners.append(winner)
        return winner

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name, ordered by prize level (high to low).

        Winners within each prize are in winning time order.
        """
        ordered = sorted(
            enumerate(prizes),
            key=lambda item: (prize_level_rank(item[1].name, item[0]), item[0]),
        )
        grouped: dict[str, list[Winner]] = {}
        for _, prize in ordered:
            grouped[prize.name] = [w for w in self._winners if w.prize_name == prize.name]
        return grouped

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the complete winner list to current_dir/awards_result_YYYYMMDD.txt."""
        date_str = datetime.now().strftime("%Y%m%d")
        path = os.path.join(os.getcwd(), f"awards_result_{date_str}.txt")
        try:
            grouped = self.get_winners_by_prize(prizes)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(
                    ["Prize Level Rank", "Prize Name", "Winning Order", "Name", "Department"]
                )
                for index, (prize_name, winners) in enumerate(grouped.items()):
                    level = prize_level_rank(prize_name, index)
                    level_text = str(level) if level < 1000 else "-"
                    for sequence, winner in enumerate(winners, start=1):
                        writer.writerow(
                            [
                                level_text,
                                prize_name,
                                sequence,
                                winner.user.name,
                                winner.user.department,
                            ]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
