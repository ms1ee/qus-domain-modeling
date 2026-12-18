import csv
import datetime
import os
import re
from dataclasses import dataclass

from lottery_system.models import Prize, User


_LEVEL_WORDS = {
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
    "sixth": 6,
}

_LEVEL_DIGITS = re.compile(
    r"^\s*(?:level\s*)?(\d+)(?:st|nd|rd|th)?\b|^\s*(\d+)(?:st|nd|rd|th)\s+prize",
    re.IGNORECASE,
)


def prize_level(name: str) -> int:
    """Derive the prize level from its name (First=1, Second=2, ...). Unknown levels sort last."""
    text = name or ""
    match = re.match(r"\s*(first|second|third|fourth|fifth|sixth)\b", text, re.IGNORECASE)
    if match:
        return _LEVEL_WORDS[match.group(1).lower()]
    match = _LEVEL_DIGITS.match(text)
    if match:
        value = match.group(1) or match.group(2)
        return int(value)
    return 99


@dataclass(frozen=True)
class Winner:
    user: User
    prize_name: str
    order: int


class ResultManager:
    """Stores winners and produces summaries and exports."""

    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize) -> Winner:
        prize_name = prize.name if isinstance(prize, Prize) else str(prize)
        winner = Winner(user=user, prize_name=prize_name, order=len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    def all_winners(self) -> list[Winner]:
        return list(self._winners)

    def _ordered_prize_names(self, prizes) -> list[str]:
        """Prize names ordered by level (high to low), including any winner's prize not listed."""
        names: list[str] = []
        for prize in prizes or []:
            name = prize.name if isinstance(prize, Prize) else str(prize)
            if name not in names:
                names.append(name)
        for w in self._winners:
            if w.prize_name not in names:
                names.append(w.prize_name)
        # Stable sort: ties keep their original (configured) order.
        return sorted(names, key=prize_level)

    def get_winners_by_prize(self, prizes) -> dict:
        """Group winners by prize name, ordered by prize level (high to low).

        Within the same prize, winners keep their winning time order.
        """
        result: dict[str, list[Winner]] = {}
        for name in self._ordered_prize_names(prizes):
            result[name] = [w for w in self._winners if w.prize_name == name]
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        """Export the complete winner list to current_dir/awards_result_YYYYMMDD.txt as CSV.

        Header: Prize,Name,Department. Rows are in prize level order,
        then winning time order.
        """
        date_str = datetime.date.today().strftime("%Y%m%d")
        path = os.path.join(os.getcwd(), f"awards_result_{date_str}.txt")
        try:
            grouped = self.get_winners_by_prize(prizes)
            with open(path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f, lineterminator="\n")
                writer.writerow(["Prize", "Name", "Department"])
                for prize_name, winners in grouped.items():
                    for w in winners:
                        writer.writerow([prize_name, w.user.name, w.user.department])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Results successfully exported to {path}"
