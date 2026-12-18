"""Winner records, grouping and CSV export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


@dataclass
class Winner:
    user: User
    prize_name: str
    winning_order: int
    drawn_at: datetime


class ResultManager:
    """Stores winners in winning order and exports them."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []
        self._counter: int = 0

    def add_winner(self, user: User, prize: Prize) -> Winner:
        self._counter += 1
        winner = Winner(
            user=user,
            prize_name=prize.name,
            winning_order=self._counter,
            drawn_at=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            if prize.name in result:
                continue
            result[prize.name] = [w for w in self._winners if w.prize_name == prize.name]
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        winners_by_prize = self.get_winners_by_prize(prizes)
        rows = [
            [winner.user.name, winner.user.department, prize_name]
            for prize_name, winners in winners_by_prize.items()
            for winner in winners
        ]
        if not rows:
            return False, "No winners to export yet."

        path = os.path.join(os.getcwd(), f"awards_result_{datetime.now():%Y%m%d}.txt")
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize"])
                writer.writerows(rows)
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
