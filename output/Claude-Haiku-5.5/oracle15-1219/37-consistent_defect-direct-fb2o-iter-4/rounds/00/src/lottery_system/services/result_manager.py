"""Winner recording, grouping and CSV/TXT export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass, field
from datetime import datetime

from ..models import Prize, User, prize_level_rank


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize_name: str
    sequence: int = 0
    won_at: datetime = field(default_factory=datetime.now)


def _prize_name(prize: Prize | str) -> str:
    return prize if isinstance(prize, str) else prize.name


class ResultManager:
    """Keeps the winner list and produces summaries and exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize | str) -> Winner:
        """Record a winner for a prize (Prize object or prize name)."""
        winner = Winner(user=user, prize_name=_prize_name(prize), sequence=len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        """Return all winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize | str]) -> dict[str, list[Winner]]:
        """Return winners grouped by prize name, in winning order.

        The dictionary keys follow the order of ``prizes``.
        """
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            name = _prize_name(prize)
            if name in result:
                continue
            result[name] = [winner for winner in self._winners if winner.prize_name == name]
        return result

    def export_to_csv(
        self,
        prizes: list[Prize | str],
        directory: str | None = None,
    ) -> tuple[bool, str]:
        """Export the winner list to ``awards_result_YYYYMMDD.txt`` in CSV format.

        Rows are ordered by prize level (high to low), then by winning time.
        Returns (success, message).
        """
        target_dir = directory if directory is not None else os.getcwd()
        file_name = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(target_dir, file_name)

        names: list[str] = []
        for prize in prizes:
            name = _prize_name(prize)
            if name not in names:
                names.append(name)
        names.sort(key=prize_level_rank)
        for winner in self._winners:
            if winner.prize_name not in names:
                names.append(winner.prize_name)

        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for name in names:
                    for winner in self._winners:
                        if winner.prize_name != name:
                            continue
                        writer.writerow(
                            [
                                winner.user.name,
                                winner.user.department,
                                winner.prize_name,
                                winner.won_at.strftime("%Y-%m-%d %H:%M:%S"),
                            ]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"

        return True, f"Winner list successfully exported to {path}"
