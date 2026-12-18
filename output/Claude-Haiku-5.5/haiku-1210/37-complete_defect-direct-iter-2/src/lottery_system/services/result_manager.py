"""Winner recording and CSV-style export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import User


@dataclass(frozen=True)
class Winner:
    """A winning record: the winning user and the prize name."""

    user: User
    prize_name: str


def _prize_name(prize) -> str:
    return prize if isinstance(prize, str) else prize.name


class ResultManager:
    """Keeps the winner list and exports it."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize) -> None:
        self._winners.append(Winner(user=user, prize_name=_prize_name(prize)))

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def clear(self) -> None:
        self._winners.clear()

    def get_winners_by_prize(self, prizes) -> dict[str, list[Winner]]:
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            result.setdefault(_prize_name(prize), [])
        for winner in self._winners:
            if winner.prize_name in result:
                result[winner.prize_name].append(winner)
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        """Export winners to awards_result_YYYYMMDD.txt in the current directory."""
        if not self._winners:
            return False, "No winners to export yet."

        order_index = {_prize_name(p): i for i, p in enumerate(prizes)}
        ordered = sorted(
            self._winners,
            key=lambda w: order_index.get(w.prize_name, len(order_index)),
        )

        filename = f"awards_result_{datetime.now().strftime('%Y%m%d')}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize"])
                for winner in ordered:
                    writer.writerow([winner.user.name, winner.user.department, winner.prize_name])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
