"""Winner recording, summarising and CSV-style export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User
from lottery_system.utils import norm


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize: Prize
    winning_order: int
    winning_time: datetime


class ResultManager:
    """Keeps all winning records of a lottery session."""

    def __init__(self):
        self._winners: list[Winner] = []
        self._winner_keys: set[str] = set()

    def add_winner(self, user, prize):
        """Record a winner. Raises ValueError if the person already won."""
        key = norm(user.name)
        if key in self._winner_keys:
            raise ValueError(f"{user.name} has already won a prize")
        self._winner_keys.add(key)
        record = Winner(
            user=user,
            prize=prize,
            winning_order=len(self._winners) + 1,
            winning_time=datetime.now(),
        )
        self._winners.append(record)
        return record

    def get_winners(self) -> list[Winner]:
        """Return all winning records in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes):
        """Return {prize name: [Winner, ...]} ordered by prize level (high to low).

        Prizes with the same level keep their sequence order; winners within a
        prize are in winning time order.
        """
        ordered = sorted(prizes, key=lambda p: p.level)  # stable sort
        result: dict[str, list[Winner]] = {}
        for prize in ordered:
            result[prize.name] = [w for w in self._winners if w.prize.name == prize.name]
        return result

    def export_to_csv(self, prizes):
        """Export winners to current_dir/awards_result_YYYYMMDD.txt in CSV format."""
        now = datetime.now()
        path = os.path.join(os.getcwd(), f"awards_result_{now:%Y%m%d}.txt")
        try:
            with open(path, "w", encoding="utf-8", newline="") as fh:
                writer = csv.writer(fh)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for prize_name, winners in self.get_winners_by_prize(prizes).items():
                    for record in winners:
                        writer.writerow([
                            record.user.name,
                            record.user.department,
                            prize_name,
                            record.winning_time.strftime("%Y-%m-%d %H:%M:%S"),
                        ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Results successfully exported to {path}"
