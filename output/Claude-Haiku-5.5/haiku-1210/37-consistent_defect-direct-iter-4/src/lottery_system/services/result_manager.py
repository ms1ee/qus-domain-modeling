"""Winner recording, ordering and CSV export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass, field
from datetime import datetime

from lottery_system.models import Prize, User

_LEVEL_KEYWORDS: list[tuple[str, int]] = [
    ("first prize", 1),
    ("second prize", 2),
    ("third prize", 3),
]


@dataclass
class Winner:
    """A recorded winning result."""

    user: User
    prize_name: str
    sequence: int
    win_time: datetime = field(default_factory=datetime.now)


def _prize_name(prize: Prize | str) -> str:
    return prize if isinstance(prize, str) else prize.name


def prize_rank(prize_name: str, round_names: list[str]) -> int:
    """Level rank: smaller is higher. Unknown prizes follow known ones in round order."""
    lowered = prize_name.casefold()
    for keyword, rank in _LEVEL_KEYWORDS:
        if keyword in lowered:
            return rank
    try:
        return 100 + round_names.index(prize_name)
    except ValueError:
        return 1000


def sort_prizes_by_level(prizes: list[Prize]) -> list[Prize]:
    """Return prizes sorted from highest to lowest level (ties keep round order)."""
    names = [prize.name for prize in prizes]
    return sorted(prizes, key=lambda p: (prize_rank(p.name, names), names.index(p.name)))


class ResultManager:
    """Keeps the complete list of winners."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize | str) -> Winner:
        winner = Winner(
            user=user,
            prize_name=_prize_name(prize),
            sequence=len(self._winners) + 1,
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        """All winners in the order they were drawn."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize] | list[str]) -> dict[str, list[Winner]]:
        """Map prize name -> winners in winning order, following the given prize order."""
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            name = _prize_name(prize)
            result[name] = [w for w in self._winners if w.prize_name == name]
        return result

    def get_sorted_winners(self, prizes: list[Prize]) -> list[Winner]:
        """Winners by prize level (high to low), then winning order within a prize."""
        names = [prize.name for prize in prizes]
        return sorted(
            self._winners,
            key=lambda w: (prize_rank(w.prize_name, names), w.sequence),
        )

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export winners to current_dir/awards_result_YYYYMMDD.txt in CSV format."""
        now = datetime.now()
        path = os.path.join(os.getcwd(), f"awards_result_{now:%Y%m%d}.txt")
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for winner in self.get_sorted_winners(prizes):
                    writer.writerow([
                        winner.user.name,
                        winner.user.department,
                        winner.prize_name,
                        winner.win_time.strftime("%Y-%m-%d %H:%M:%S"),
                    ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
