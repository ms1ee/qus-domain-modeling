"""Winner recording, grouping and CSV export."""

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
    """Stores winners in drawing order and exports them."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(user, prize.name)
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict[str, list[Winner]]:
        result: dict[str, list[Winner]] = {}
        for prize in prizes or []:
            result[prize.name] = [w for w in self._winners if w.prize_name == prize.name]
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        filename = f"awards_result_{datetime.now().strftime('%Y%m%d')}.txt"
        path = os.path.join(os.getcwd(), filename)

        # Winners ordered by the given prize sequence; any winner whose prize
        # is not in the list is appended afterwards so nothing is lost.
        ordered: list[Winner] = []
        seen_ids: set[int] = set()
        for prize in prizes or []:
            for winner in self._winners:
                if winner.prize_name == prize.name and id(winner) not in seen_ids:
                    ordered.append(winner)
                    seen_ids.add(id(winner))
        for winner in self._winners:
            if id(winner) not in seen_ids:
                ordered.append(winner)
                seen_ids.add(id(winner))

        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(["Name", "Department", "Prize"])
                for winner in ordered:
                    writer.writerow(
                        [winner.user.name, winner.user.department, winner.prize_name]
                    )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
