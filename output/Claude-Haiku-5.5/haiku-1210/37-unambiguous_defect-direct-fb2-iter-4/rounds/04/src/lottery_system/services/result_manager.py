"""Winner recording, grouping and CSV-style export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User, normalize_text, prize_rank


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize_name: str
    draw_order: int


class ResultManager:
    """Keeps the complete list of winners for the current lottery."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []
        self._winner_keys: set[str] = set()

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner. Raises ValueError if the person has already won."""
        key = normalize_text(user.name)
        if key in self._winner_keys:
            raise ValueError(f"{user.name} has already won a prize")
        self._winner_keys.add(key)
        winner = Winner(user=user, prize_name=prize.name, draw_order=len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name, ordered from high to low prize level.

        Every recorded winner is included exactly once, even if its prize is not
        in `prizes`. Within the same prize, winners are listed in winning time order.
        """
        prize_names: list[str] = []
        for prize in prizes:
            if prize.name not in prize_names:
                prize_names.append(prize.name)
        for winner in self._winners:
            if winner.prize_name not in prize_names:
                prize_names.append(winner.prize_name)

        ordered = sorted(
            enumerate(prize_names),
            key=lambda item: (prize_rank(item[1]), item[0]),
        )
        grouped: dict[str, list[Winner]] = {}
        for _, prize_name in ordered:
            grouped[prize_name] = [
                winner for winner in self._winners if winner.prize_name == prize_name
            ]
        return grouped

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list to current_dir/awards_result_YYYYMMDD.txt in CSV format.

        The file starts with a header row "Prize Name,Name,Department", followed by one
        row per winner, grouped by prize level (high to low) and in winning order.
        """
        grouped = self.get_winners_by_prize(prizes)
        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Prize Name", "Name", "Department"])
                for prize_name, winners in grouped.items():
                    for winner in winners:
                        writer.writerow([
                            prize_name,
                            winner.user.name,
                            winner.user.department,
                        ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Results successfully exported to {path}"
