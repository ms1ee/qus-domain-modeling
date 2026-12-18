"""Winner tracking, summary ordering and CSV/TXT export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass, field
from datetime import datetime

from lottery_system.models import Prize, User, prize_level


@dataclass(frozen=True)
class Winner:
    """A winning record."""

    user: User
    prize_name: str
    won_at: datetime = field(default_factory=datetime.now)


def _prize_name(prize: Prize | str) -> str:
    return prize.name if isinstance(prize, Prize) else str(prize)


class ResultManager:
    """Keeps the winner list in real time and produces ordered summaries."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize | str) -> None:
        """Record a winner for the given prize."""
        self._winners.append(Winner(user=user, prize_name=_prize_name(prize)))

    def get_all_winners(self) -> list[Winner]:
        """Return all winners in winning order."""
        return list(self._winners)

    def _ordered_prizes(self, prizes: list[Prize] | list[str]) -> list[str]:
        """Prize names sorted by level (high to low), keeping addition order on ties."""
        names = [_prize_name(prize) for prize in prizes]
        indexed = sorted(enumerate(names), key=lambda item: (prize_level(item[1]), item[0]))
        return [name for _, name in indexed]

    def get_winners_by_prize(self, prizes: list[Prize] | list[str]) -> dict[str, list[Winner]]:
        """Winners grouped by prize name, ordered by prize level then winning time."""
        result: dict[str, list[Winner]] = {}
        for name in self._ordered_prizes(prizes):
            if name in result:
                continue
            result[name] = [winner for winner in self._winners if winner.prize_name == name]
        return result

    def export_to_csv(self, prizes: list[Prize] | list[str]) -> tuple[bool, str]:
        """Export the winner list to current_dir/awards_result_YYYYMMDD.txt in CSV format."""
        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        grouped = self.get_winners_by_prize(prizes)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for prize_name, winners in grouped.items():
                    for winner in winners:
                        writer.writerow(
                            [
                                winner.user.name,
                                winner.user.department,
                                prize_name,
                                winner.won_at.strftime("%Y-%m-%d %H:%M:%S"),
                            ]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
