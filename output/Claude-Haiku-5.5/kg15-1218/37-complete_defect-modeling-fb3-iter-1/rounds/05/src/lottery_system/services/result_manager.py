"""Winner recording, summarising and CSV export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


@dataclass
class Winner:
    user: User
    prize: Prize
    winning_order: int


class ResultManager:
    """Stores winning results and exports them."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(user=user, prize=prize, winning_order=len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        result: dict[str, list[Winner]] = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            if winner.prize.name in result:
                result[winner.prize.name].append(winner)
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        date_str = datetime.now().strftime("%Y%m%d")
        file_path = os.path.join(os.getcwd(), f"awards_result_{date_str}.txt")

        ordered: list[Winner] = []
        seen_ids: set[int] = set()
        by_prize = self.get_winners_by_prize(prizes)
        for prize in prizes:
            for winner in by_prize.get(prize.name, []):
                ordered.append(winner)
                seen_ids.add(id(winner))
        for winner in sorted(self._winners, key=lambda w: w.winning_order):
            if id(winner) not in seen_ids:
                ordered.append(winner)
                seen_ids.add(id(winner))

        try:
            with open(file_path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(["Name", "Department", "Prize"])
                for winner in ordered:
                    writer.writerow([winner.user.name, winner.user.department, winner.prize.name])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Results successfully exported to {file_path}"
