"""Winner recording, grouping and CSV export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


def _prize_name(prize) -> str:
    """Accept a Prize object or a plain prize name."""
    if isinstance(prize, str):
        return prize
    return str(getattr(prize, "name", prize))


def _user_of(user) -> User:
    """Accept a User object, or a (name, department) tuple/list."""
    if isinstance(user, User):
        return user
    if isinstance(user, (tuple, list)) and len(user) >= 2:
        return User(str(user[0]), str(user[1]))
    name = getattr(user, "name", user)
    department = getattr(user, "department", "")
    return User(str(name), str(department))


@dataclass(frozen=True)
class Winner:
    user: User
    prize_name: str


class ResultManager:
    """Stores winners in drawing order and exports them."""

    CSV_HEADER = ["Name", "Department", "Prize"]

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user, prize) -> Winner:
        winner = Winner(_user_of(user), _prize_name(prize))
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict[str, list[Winner]]:
        result: dict[str, list[Winner]] = {}
        for prize in prizes or []:
            name = _prize_name(prize)
            result[name] = [w for w in self._winners if w.prize_name == name]
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        filename = f"awards_result_{datetime.now().strftime('%Y%m%d')}.txt"
        path = os.path.join(os.getcwd(), filename)

        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(self.CSV_HEADER)
                for winner in self._winners:
                    writer.writerow(
                        [winner.user.name, winner.user.department, winner.prize_name]
                    )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
