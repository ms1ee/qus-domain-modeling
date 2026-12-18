"""Winner records, grouping and CSV export."""

import csv
import os
from dataclasses import dataclass, field
from datetime import datetime

from lottery_system.models import Prize, User


def _prize_name_of(prize) -> str:
    return prize if isinstance(prize, str) else prize.name


@dataclass
class Winner:
    user: User
    prize_name: str = ""
    winning_order: int = 0
    drawn_at: datetime = field(default_factory=datetime.now)


class ResultManager:
    """Stores winners in winning order and exports them."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []
        self._counter: int = 0

    def add_winner(self, user: User, prize: Prize | str) -> Winner:
        self._counter += 1
        winner = Winner(
            user=user,
            prize_name=_prize_name_of(prize),
            winning_order=self._counter,
            drawn_at=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list) -> dict[str, list[Winner]]:
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            name = _prize_name_of(prize)
            if name in result:
                continue
            result[name] = [w for w in self._winners if w.prize_name == name]
        return result

    def export_to_csv(self, prizes: list) -> tuple[bool, str]:
        winners_by_prize = self.get_winners_by_prize(prizes)
        rows = [
            [winner.user.name, winner.user.department, prize_name]
            for prize_name, winners in winners_by_prize.items()
            for winner in winners
        ]

        path = os.path.join(os.getcwd(), f"awards_result_{datetime.now():%Y%m%d}.txt")
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize"])
                writer.writerows(rows)
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
