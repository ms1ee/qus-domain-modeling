"""Winner recording, ranking, display grouping and CSV export."""
import csv
import datetime
import os
import re
from dataclasses import dataclass

from lottery_system.models import Prize, User, normalize

_LEVEL_PATTERNS = (
    (re.compile(r"\b(first|1st)\b", re.IGNORECASE), 1),
    (re.compile(r"\b(second|2nd)\b", re.IGNORECASE), 2),
    (re.compile(r"\b(third|3rd)\b", re.IGNORECASE), 3),
)


def prize_level(prize_name: str) -> int:
    """Return the level of a prize (1 = highest). Unknown levels rank last."""
    for pattern, level in _LEVEL_PATTERNS:
        if pattern.search(prize_name):
            return level
    return 99


@dataclass
class Winner:
    """A single winning record."""
    user: User
    prize_name: str
    sequence: int
    won_at: datetime.datetime


class ResultManager:
    """Stores winners and produces ordered results."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []
        self._winner_keys: set[str] = set()
        self._sequence = 0

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner. Raises ValueError if the person already won."""
        key = normalize(user.name)
        if key in self._winner_keys:
            raise ValueError(f"'{user.name}' has already won a prize.")
        self._sequence += 1
        winner = Winner(
            user=user,
            prize_name=str(getattr(prize, "name", prize)),
            sequence=self._sequence,
            won_at=datetime.datetime.now(),
        )
        self._winner_keys.add(key)
        self._winners.append(winner)
        return winner

    @staticmethod
    def sort_prizes_by_level(prizes: list[Prize]) -> list[Prize]:
        """Sort prizes from highest to lowest level; ties keep addition order."""
        return sorted(prizes, key=lambda prize: prize_level(prize.name))

    def get_ranked_winners(self, prizes: list[Prize]) -> list[Winner]:
        """All winners ordered by prize level, then by winning time."""
        ranked: list[Winner] = []
        for prize in self.sort_prizes_by_level(prizes):
            ranked.extend(w for w in self._winners if w.prize_name == prize.name)
        return ranked

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Map prize name to its winners (in winning order), prizes ordered high to low."""
        result: dict[str, list[Winner]] = {}
        for prize in self.sort_prizes_by_level(prizes):
            result[prize.name] = [w for w in self._winners if w.prize_name == prize.name]
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the complete winner list to awards_result_YYYYMMDD.txt in CWD."""
        filename = f"awards_result_{datetime.date.today():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for winner in self.get_ranked_winners(prizes):
                    writer.writerow([
                        winner.user.name,
                        winner.user.department,
                        winner.prize_name,
                        winner.won_at.strftime("%Y-%m-%d %H:%M:%S"),
                    ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
