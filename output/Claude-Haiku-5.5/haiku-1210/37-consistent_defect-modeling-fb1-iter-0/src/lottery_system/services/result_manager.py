"""Winner recording, grouping and CSV/txt export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize: Prize
    winning_order: int
    winning_time: datetime

    @property
    def prize_name(self) -> str:
        return self.prize.name


class ResultManager:
    """Keeps the winner list in real time and exports it."""

    def __init__(self):
        self._winners: list[Winner] = []
        self._counter = 0

    def add_winner(self, user: User, prize: Prize) -> Winner:
        if any(winner.user.name == user.name for winner in self._winners):
            raise ValueError(f"{user.name} has already won a prize.")
        self._counter += 1
        winner = Winner(
            user=user,
            prize=prize,
            winning_order=self._counter,
            winning_time=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        return sorted(self._winners, key=lambda w: w.winning_order)

    def get_winners_by_prize(self, prizes) -> dict[str, list[Winner]]:
        """Winners grouped by prize name, following the given prize order.
        Within each prize, winners are in winning time order."""
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            matched = [w for w in self._winners if w.prize.name == prize.name]
            result[prize.name] = sorted(matched, key=lambda w: w.winning_order)
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        """Export winners to current_dir/awards_result_YYYYMMDD.txt in CSV format."""
        if not self._winners:
            return False, "No winners to export."

        ordered_prizes = sorted(list(prizes), key=lambda p: p.level)
        grouped = self.get_winners_by_prize(ordered_prizes)
        file_name = f"awards_result_{datetime.now().strftime('%Y%m%d')}.txt"
        file_path = os.path.join(os.getcwd(), file_name)

        try:
            with open(file_path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for prize in ordered_prizes:
                    for winner in grouped.get(prize.name, []):
                        writer.writerow([
                            winner.user.name,
                            winner.user.department,
                            prize.name,
                            winner.winning_time.strftime(TIME_FORMAT),
                        ])
        except OSError as exc:
            return False, f"Export failed: {exc}"

        return True, f"Results successfully exported to {file_path}"
