"""Winner recording, grouping and CSV-format export."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.config import EXPORT_HEADER
from lottery_system.models import Prize, User


@dataclass
class Winner:
    """A winning record linking a participant to a prize."""

    user: User
    prize: Prize
    winning_time: datetime
    winning_order: int

    @property
    def name(self) -> str:
        return self.user.name

    @property
    def department(self) -> str:
        return self.user.department

    @property
    def prize_name(self) -> str:
        return self.prize.name


class ResultManager:
    """Keeps the winner list in real time and produces summaries and exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []
        self._counter: int = 0

    def add_winner(self, user: User, prize: Prize) -> Winner:
        self._counter += 1
        winner = Winner(
            user=user,
            prize=prize,
            winning_time=datetime.now(),
            winning_order=self._counter,
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        """Return all winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Map each prize name to its winners in winning order."""
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            result[prize.name] = [w for w in self._winners if w.prize.name == prize.name]
        return result

    def get_ranked_winners(self, prizes: list[Prize] | None = None) -> list[Winner]:
        """Winners sorted by prize level (high to low), then prize sequence, then winning order."""
        position = {p.name: i for i, p in enumerate(prizes or [])}
        allowed = None if prizes is None else set(position)
        items = [w for w in self._winners if allowed is None or w.prize.name in allowed]

        def sort_key(w: Winner) -> tuple[int, int, int]:
            return (
                w.prize.level,
                position.get(w.prize.name, len(position)),
                w.winning_order,
            )

        return sorted(items, key=sort_key)

    def export_to_csv(self, prizes: list[Prize], directory: str | None = None) -> tuple[bool, str]:
        """Export the ranked winner list to awards_result_YYYYMMDD.txt in CSV format.

        The file is always written; when there are no winners it contains only the header.
        """
        winners = self.get_ranked_winners(prizes)

        base_dir = directory or os.getcwd()
        filename = f"awards_result_{datetime.now().strftime('%Y%m%d')}.txt"
        path = os.path.join(base_dir, filename)
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(EXPORT_HEADER)
                for w in winners:
                    writer.writerow(
                        [
                            w.name,
                            w.department,
                            w.prize_name,
                            w.winning_time.strftime("%Y-%m-%d %H:%M:%S"),
                        ]
                    )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
