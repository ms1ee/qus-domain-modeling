"""Winner tracking, grouping by prize level and CSV export."""
from __future__ import annotations

import csv
import io
import os
from dataclasses import dataclass, field
from datetime import datetime

from lottery_system.models import Prize, User


def prize_level(name: str) -> int:
    """Infer prize level from its name (1 = highest). Unknown levels sort last."""
    lowered = name.casefold()
    if lowered.startswith("first") or "first prize" in lowered:
        return 1
    if lowered.startswith("second") or "second prize" in lowered:
        return 2
    if lowered.startswith("third") or "third prize" in lowered:
        return 3
    return 99


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize_name: str = ""
    winning_order: int = 0
    winning_time: datetime = field(default_factory=datetime.now)

    @property
    def name(self) -> str:
        return self.user.name

    @property
    def department(self) -> str:
        return self.user.department


class ResultManager:
    """Keeps the complete winner list in real time."""

    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize) -> Winner:
        """Record a winner for a prize."""
        prize_name = prize.name if isinstance(prize, Prize) else str(prize)
        order = sum(1 for w in self._winners if w.prize_name == prize_name) + 1
        winner = Winner(user=user, prize_name=prize_name, winning_order=order,
                        winning_time=datetime.now())
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        """All winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict:
        """Map prize name to winners, ordered by prize level (high to low).

        Within a prize, winners are in winning time order.
        """
        ordered = sorted(prizes, key=lambda p: prize_level(p.name))
        result: dict[str, list[Winner]] = {}
        for prize in ordered:
            result[prize.name] = [w for w in self._winners if w.prize_name == prize.name]
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        """Export winners to current_dir/awards_result_YYYYMMDD.txt in CSV format."""
        now = datetime.now()
        path = os.path.join(os.getcwd(), f"awards_result_{now:%Y%m%d}.txt")
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
        for prize_name, winners in self.get_winners_by_prize(prizes).items():
            for winner in winners:
                writer.writerow([
                    winner.user.name,
                    winner.user.department,
                    prize_name,
                    f"{winner.winning_time:%Y-%m-%d %H:%M:%S}",
                ])
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                handle.write(buffer.getvalue())
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Results successfully exported to {path}"
