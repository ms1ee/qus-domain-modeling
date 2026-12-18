"""Winner recording, summarizing and CSV export."""

import csv
import io
import os
import re
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User

_ORDINALS = (
    "first", "second", "third", "fourth", "fifth",
    "sixth", "seventh", "eighth", "ninth", "tenth",
)
_LEVEL_PATTERN = re.compile(r"\b(" + "|".join(_ORDINALS) + r")\b")
_UNRANKED = len(_ORDINALS) + 1


def prize_rank(prize_name: str) -> int:
    """Return a level rank (1 = highest). Unrecognized names rank last."""
    match = _LEVEL_PATTERN.search(prize_name.casefold())
    if not match:
        return _UNRANKED
    return _ORDINALS.index(match.group(1)) + 1


@dataclass(frozen=True)
class Winner:
    """A recorded winner."""

    user: User
    prize_name: str
    order: int  # global winning sequence number (1-based)


class ResultManager:
    """Stores winners in winning order and produces summaries/exports."""

    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize) -> None:
        """Record a winner for a prize (Prize object or prize name)."""
        prize_name = getattr(prize, "name", prize)
        self._winners.append(
            Winner(user=user, prize_name=prize_name, order=len(self._winners) + 1)
        )

    def get_all_winners(self) -> list[Winner]:
        """Return all winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict:
        """Return winners grouped by prize name, ordered by prize level (high to low).

        Within a prize, winners keep their winning time order.
        """
        ordered_prizes = sorted(prizes, key=lambda p: prize_rank(p.name))
        result: dict[str, list[Winner]] = {}
        for prize in ordered_prizes:
            result[prize.name] = [w for w in self._winners if w.prize_name == prize.name]
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        """Export the winner list as CSV to <cwd>/awards_result_YYYYMMDD.txt."""
        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        grouped = self.get_winners_by_prize(prizes)

        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["Prize Name", "Winner Name", "Department", "Winning Order"])
        for prize_name, winners in grouped.items():
            for winner in winners:
                writer.writerow(
                    [prize_name, winner.user.name, winner.user.department, winner.order]
                )

        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                handle.write(buffer.getvalue())
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
