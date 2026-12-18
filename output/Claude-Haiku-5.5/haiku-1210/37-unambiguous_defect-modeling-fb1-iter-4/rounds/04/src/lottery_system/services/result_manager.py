"""Winner recording, grouping and CSV-style export."""

import csv
import datetime
import os
from dataclasses import dataclass

from lottery_system.models import Prize, User


@dataclass
class Winner:
    user: User
    prize_name: str
    prize_level: int
    winning_order: int
    winning_time: datetime.datetime


class ResultManager:
    """Stores all winners in winning order."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        order = sum(1 for winner in self._winners if winner.prize_name == prize.name) + 1
        winner = Winner(
            user=user,
            prize_name=prize.name,
            prize_level=prize.level,
            winning_order=order,
            winning_time=datetime.datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            result[prize.name] = sorted(
                (winner for winner in self._winners if winner.prize_name == prize.name),
                key=lambda winner: winner.winning_order,
            )
        return result

    def _ordered_winners(self, prizes: list[Prize]) -> list[Winner]:
        ordered_prizes = sorted(prizes, key=lambda p: (p.level, p.sequence_number))
        position = {prize.name: index for index, prize in enumerate(ordered_prizes)}
        return sorted(
            self._winners,
            key=lambda w: (position.get(w.prize_name, len(ordered_prizes)), w.winning_order),
        )

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        filename = f"awards_result_{datetime.date.today():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(
                    [
                        "Prize Level",
                        "Prize Name",
                        "Winning Order",
                        "Name",
                        "Department",
                        "Winning Time",
                    ]
                )
                for winner in self._ordered_winners(prizes):
                    writer.writerow(
                        [
                            winner.prize_level,
                            winner.prize_name,
                            winner.winning_order,
                            winner.user.name,
                            winner.user.department,
                            winner.winning_time.strftime("%Y-%m-%d %H:%M:%S"),
                        ]
                    )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
