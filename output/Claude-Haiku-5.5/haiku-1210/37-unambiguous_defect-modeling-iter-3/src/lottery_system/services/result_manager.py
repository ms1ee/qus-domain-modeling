"""Winner recording, grouping and CSV export."""

import csv
import io
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


@dataclass
class Winner:
    user: User
    prize: Prize
    win_order: int
    win_time: datetime


class ResultManager:
    """Maintains the real-time winner list."""

    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user, prize) -> Winner:
        winner = Winner(
            user=user,
            prize=prize,
            win_order=len(self._winners) + 1,
            win_time=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict[str, list[Winner]]:
        grouped: dict[str, list[Winner]] = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            if winner.prize.name in grouped:
                grouped[winner.prize.name].append(winner)
        return grouped

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        ordered_prizes = sorted(prizes, key=lambda prize: prize.level)
        grouped = self.get_winners_by_prize(ordered_prizes)

        rows = []
        for prize in ordered_prizes:
            for winner in grouped.get(prize.name, []):
                rows.append([
                    prize.name,
                    prize.level,
                    winner.win_order,
                    winner.user.name,
                    winner.user.department,
                    winner.win_time.strftime("%Y-%m-%d %H:%M:%S"),
                ])
        if not rows:
            return False, "No winners to export."

        file_name = f"awards_result_{datetime.now().strftime('%Y%m%d')}.txt"
        file_path = os.path.join(os.getcwd(), file_name)
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["Prize Name", "Prize Level", "Win Order", "Name", "Department", "Win Time"])
        writer.writerows(rows)
        try:
            with open(file_path, "w", encoding="utf-8", newline="") as handle:
                handle.write(buffer.getvalue())
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Results successfully exported to {file_path}"
