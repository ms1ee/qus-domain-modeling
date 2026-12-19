"""Winner recording, grouping and CSV-style export."""

from __future__ import annotations

import csv
import io
import os
from dataclasses import dataclass
from datetime import date

from lottery_system.models import Prize, User


@dataclass
class Winner:
    user: User
    prize: Prize

    @property
    def prize_name(self) -> str:
        return self.prize.name


class ResultManager:
    """Stores all winners in the order they were drawn."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> None:
        self._winners.append(Winner(user, prize))

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict:
        grouped: dict[str, list[Winner]] = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            if winner.prize.name in grouped:
                grouped[winner.prize.name].append(winner)
        return grouped

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        filename = f"awards_result_{date.today().strftime('%Y%m%d')}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            grouped = self.get_winners_by_prize(prizes)
            buffer = io.StringIO()
            writer = csv.writer(buffer, lineterminator="\n")
            writer.writerow(["Name", "Department", "Prize Name"])
            for prize in prizes:
                for winner in grouped.get(prize.name, []):
                    writer.writerow([winner.user.name, winner.user.department, prize.name])
            # Include any winner whose prize was not in the supplied list.
            known = {prize.name for prize in prizes}
            for winner in self._winners:
                if winner.prize.name not in known:
                    writer.writerow(
                        [winner.user.name, winner.user.department, winner.prize.name]
                    )
            with open(path, "w", encoding="utf-8", newline="") as handle:
                handle.write(buffer.getvalue())
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
