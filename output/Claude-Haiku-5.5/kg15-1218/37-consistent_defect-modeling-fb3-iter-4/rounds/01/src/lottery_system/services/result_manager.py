"""Winner tracking, summary grouping and CSV export."""

import csv
import io
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User, prize_level


@dataclass
class Winner:
    user: User
    prize: Prize
    winning_time: datetime
    order_in_prize: int = 1


class ResultManager:
    """Keeps the complete winner list in winning order."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []
        self._winner_names: set[str] = set()

    def add_winner(self, user: User, prize: Prize) -> Winner:
        if user.name in self._winner_names:
            raise ValueError(f"{user.name} has already won a prize.")
        order = sum(1 for winner in self._winners if winner.prize.name == prize.name) + 1
        winner = Winner(user=user, prize=prize, winning_time=datetime.now(), order_in_prize=order)
        self._winners.append(winner)
        self._winner_names.add(user.name)
        return winner

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name, ordered by prize level (high to low), then winning time."""
        result: dict[str, list[Winner]] = {}
        for prize in sorted(prizes, key=lambda item: prize_level(item.name)):
            if prize.name in result:
                continue
            result[prize.name] = [w for w in self._winners if w.prize.name == prize.name]
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        try:
            grouped = self.get_winners_by_prize(prizes)
            filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
            path = os.path.join(os.getcwd(), filename)
            buffer = io.StringIO()
            writer = csv.writer(buffer, lineterminator="\n")
            writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
            for winners in grouped.values():
                for winner in winners:
                    writer.writerow([
                        winner.user.name,
                        winner.user.department,
                        winner.prize.name,
                        f"{winner.winning_time:%Y-%m-%d %H:%M:%S}",
                    ])
            with open(path, "w", encoding="utf-8", newline="") as handle:
                handle.write(buffer.getvalue())
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
