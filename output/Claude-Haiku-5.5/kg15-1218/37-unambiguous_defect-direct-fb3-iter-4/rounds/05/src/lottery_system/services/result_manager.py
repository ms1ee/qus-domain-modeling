"""Winner recording, grouped summaries and CSV-style export."""

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


@dataclass
class Winner:
    """A winning record. `order` is the 1-based winning time order (optional)."""

    user: User
    prize: Prize
    order: int = 0


def _prize_name(prize) -> str:
    return prize.name if hasattr(prize, "name") else str(prize)


def prize_level(name: str) -> int:
    """Return numeric prize level: First=1, Second=2, Third=3, others=4."""
    lower = str(name).lower()
    if re.search(r"\b(first|1st|grand)\b", lower):
        return 1
    if re.search(r"\b(second|2nd)\b", lower):
        return 2
    if re.search(r"\b(third|3rd)\b", lower):
        return 3
    return 4


def sort_prizes_by_level(prizes) -> list[Prize]:
    """Sort prizes from high to low level; addition order preserved within a level."""
    return sorted(prizes, key=lambda p: prize_level(_prize_name(p)))


class ResultManager:
    """Keeps the complete winner list in winning order."""

    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user, prize):
        winner = Winner(user=user, prize=prize, order=len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict:
        """Return winners grouped by prize name, ordered by prize level then winning time."""
        result: dict[str, list[Winner]] = {}
        for prize in sort_prizes_by_level(prizes):
            name = _prize_name(prize)
            result[name] = [w for w in self._winners if _prize_name(w.prize) == name]
        return result

    def _ordered_rows(self, prizes) -> list[tuple[str, User]]:
        """Rows (prize name, user) ordered by prize level, then winning time."""
        rows: list[tuple[str, User]] = []
        grouped = self.get_winners_by_prize(prizes)
        listed = set()
        for prize_name, winners in grouped.items():
            for w in winners:
                rows.append((prize_name, w.user))
                listed.add(id(w))
        # Winners whose prize was not in the given list are appended at the end.
        for w in self._winners:
            if id(w) not in listed:
                rows.append((_prize_name(w.prize), w.user))
        return rows

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        """Export the winner list to current_dir/awards_result_YYYYMMDD.txt in CSV format.

        Columns: Name, Department, Prize Name. Rows ordered by prize level (high to low),
        then winning time order within the same prize. Lines end with '\\n'.
        """
        filename = f"awards_result_{datetime.now().strftime('%Y%m%d')}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            rows = self._ordered_rows(prizes)
            with open(path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f, lineterminator="\n")
                writer.writerow(["Name", "Department", "Prize Name"])
                for prize_name, user in rows:
                    writer.writerow([user.name, user.department, prize_name])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
