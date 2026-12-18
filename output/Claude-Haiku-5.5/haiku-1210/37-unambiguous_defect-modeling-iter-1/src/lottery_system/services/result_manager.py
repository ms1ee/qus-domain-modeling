"""Winner records, result summaries and CSV-style export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


@dataclass
class Winner:
    """A single winning record."""

    user: User
    prize: Prize
    winning_order: int
    won_at: datetime

    @property
    def prize_name(self) -> str:
        return self.prize.name


class ResultManager:
    """Keeps the winner list in real time and exports it."""

    EXPORT_HEADER = [
        "Prize Level",
        "Prize Name",
        "Winning Order",
        "Name",
        "Department",
        "Won At",
    ]

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def winner_names(self) -> set[str]:
        return {winner.user.name for winner in self._winners}

    def all_winners(self) -> list[Winner]:
        return list(self._winners)

    def add_winner(self, user: User, prize: Prize) -> Winner:
        if user.name in self.winner_names():
            raise ValueError(f"{user.name} has already won a prize")
        winner = Winner(
            user=user,
            prize=prize,
            winning_order=len(self._winners) + 1,
            won_at=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        result: dict[str, list[Winner]] = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            result.setdefault(winner.prize.name, []).append(winner)
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        if not self._winners:
            return False, "No winners to export yet."
        grouped = self.get_winners_by_prize(prizes)
        date_text = datetime.now().strftime("%Y%m%d")
        path = os.path.join(os.getcwd(), f"awards_result_{date_text}.txt")
        ordered_prizes = sorted(prizes, key=lambda prize: prize.level)
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(self.EXPORT_HEADER)
                for prize in ordered_prizes:
                    for winner in grouped.get(prize.name, []):
                        writer.writerow([
                            prize.level,
                            prize.name,
                            winner.winning_order,
                            winner.user.name,
                            winner.user.department,
                            winner.won_at.strftime("%Y-%m-%d %H:%M:%S"),
                        ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Results successfully exported to {path}"
