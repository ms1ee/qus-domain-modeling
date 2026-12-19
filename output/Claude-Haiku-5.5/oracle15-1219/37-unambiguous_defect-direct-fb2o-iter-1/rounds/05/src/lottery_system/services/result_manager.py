"""Winner recording, ordering and CSV export."""
from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


_LEVEL_RANKS = {"first": 1, "second": 2, "third": 3}


def prize_level_rank(prize_name: str) -> int:
    """Lower value means higher prize level. Unknown levels sort last."""
    lowered = prize_name.casefold()
    for word, rank in _LEVEL_RANKS.items():
        if word in lowered:
            return rank
    return len(_LEVEL_RANKS) + 1


def _prize_name_of(prize) -> str:
    return prize.name if isinstance(prize, Prize) else str(prize)


@dataclass(frozen=True)
class Winner:
    """A winning record."""

    user: User
    prize_name: str
    position: int  # 1-based winning order within the same prize


class ResultManager:
    """Keeps all winners in winning order and produces summaries/exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize) -> Winner:
        prize_name = _prize_name_of(prize)
        position = sum(1 for w in self._winners if w.prize_name == prize_name) + 1
        winner = Winner(user=user, prize_name=prize_name, position=position)
        self._winners.append(winner)
        return winner

    def all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_round_winners(self, prize_name: str) -> list[Winner]:
        return [w for w in self._winners if w.prize_name == prize_name]

    def get_winners_by_prize(self, prizes) -> dict[str, list[Winner]]:
        """Return winners grouped by prize name, ordered from highest to lowest level."""
        names = [_prize_name_of(p) for p in (prizes or [])]
        ordered = sorted(names, key=prize_level_rank)
        result: dict[str, list[Winner]] = {}
        for name in ordered:
            result[name] = [w for w in self._winners if w.prize_name == name]
        return result

    def _complete_ordered_winners(self, prizes) -> list[Winner]:
        """All winners: prizes in level order first, then any remaining winners in winning order."""
        grouped = self.get_winners_by_prize(prizes)
        ordered: list[Winner] = []
        for winners in grouped.values():
            ordered.extend(winners)
        seen = {id(w) for w in ordered}
        for winner in self._winners:
            if id(winner) not in seen:
                ordered.append(winner)
        return ordered

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        """Export the complete winner list to current_dir/awards_result_YYYYMMDD.txt as CSV.

        Each row holds the relevant winner details: name, department, prize name.
        Rows use plain '\\n' line endings.
        """
        rows = [
            [winner.user.name, winner.user.department, winner.prize_name]
            for winner in self._complete_ordered_winners(prizes)
        ]

        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerows(rows)
        except OSError as exc:
            return False, f"Export failed: {exc}"
        if not rows:
            return True, f"Results successfully exported to {path} (no winners recorded)"
        return True, f"Results successfully exported to {path}"
