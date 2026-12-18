import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


@dataclass(frozen=True)
class Winner:
    user: User
    prize_name: str


class ResultManager:
    """Keeps the winner list and exports it."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize | str) -> Winner:
        if any(winner.user.name == user.name for winner in self._winners):
            raise ValueError(f"'{user.name}' has already won a prize.")
        prize_name = prize.name if isinstance(prize, Prize) else str(prize)
        winner = Winner(user=user, prize_name=prize_name)
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            result[prize.name] = [w for w in self._winners if w.prize_name == prize.name]
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        filename = f"awards_result_{datetime.now().strftime('%Y%m%d')}.txt"
        path = os.path.join(os.getcwd(), filename)

        ordered_names = [prize.name for prize in prizes]
        for winner in self._winners:
            if winner.prize_name not in ordered_names:
                ordered_names.append(winner.prize_name)

        rows = []
        for prize_name in ordered_names:
            for winner in self._winners:
                if winner.prize_name == prize_name:
                    rows.append([winner.user.name, winner.user.department, winner.prize_name])

        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize"])
                writer.writerows(rows)
        except OSError as exc:
            return False, f"Export failed: {exc}"

        return True, f"Result successfully exported to {path}"
