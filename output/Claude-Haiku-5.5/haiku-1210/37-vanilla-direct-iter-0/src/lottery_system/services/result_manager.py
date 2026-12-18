from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import date, datetime

from lottery_system.models import User


@dataclass
class Winner:
    user: User
    prize_name: str
    sequence: int
    won_at: str


class ResultManager:
    """Records winners and produces summaries and exports."""

    HEADER = ["Name", "Department", "Prize Name", "Winning Time"]
    LEVEL_KEYWORDS = (("first", 1), ("second", 2), ("third", 3), ("fourth", 4), ("fifth", 5))

    def __init__(self) -> None:
        self._winners: list[Winner] = []
        self._counter = 0

    @property
    def winners(self) -> list[Winner]:
        return list(self._winners)

    def add_winner(self, user: User, prize) -> Winner:
        prize_name = prize if isinstance(prize, str) else prize.name
        self._counter += 1
        winner = Winner(
            user=user,
            prize_name=prize_name,
            sequence=self._counter,
            won_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        self._winners.append(winner)
        return winner

    def _level_rank(self, prize_name: str) -> int:
        lowered = prize_name.lower()
        for keyword, rank in self.LEVEL_KEYWORDS:
            if keyword in lowered:
                return rank
        return 99

    def get_winners_by_prize(self, prizes) -> dict[str, list[Winner]]:
        names: list[str] = []
        for prize in prizes:
            name = prize if isinstance(prize, str) else prize.name
            if name not in names:
                names.append(name)
        for winner in self._winners:
            if winner.prize_name not in names:
                names.append(winner.prize_name)

        # Stable sort: prize level from high to low, unknown levels keep original order.
        names.sort(key=self._level_rank)

        result: dict[str, list[Winner]] = {}
        for name in names:
            matched = [w for w in self._winners if w.prize_name == name]
            result[name] = sorted(matched, key=lambda w: w.sequence)
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        grouped = self.get_winners_by_prize(prizes)
        filename = f"awards_result_{date.today():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(self.HEADER)
                for winners in grouped.values():
                    for winner in winners:
                        writer.writerow([
                            winner.user.name,
                            winner.user.department,
                            winner.prize_name,
                            winner.won_at,
                        ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
