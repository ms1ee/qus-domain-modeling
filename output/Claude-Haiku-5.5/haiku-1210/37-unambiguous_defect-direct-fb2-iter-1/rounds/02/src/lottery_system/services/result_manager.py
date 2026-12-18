import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User

_LEVEL_WORDS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5}


def prize_level_rank(name: str) -> int:
    """Lower rank means higher prize level. Unknown levels sort last."""
    lowered = name.casefold()
    for word, rank in _LEVEL_WORDS.items():
        if re.search(rf"\b{word}\b", lowered):
            return rank
    return 99


@dataclass
class Winner:
    user: User
    prize: Prize
    sequence: int


class ResultManager:
    """Stores winners in winning order and produces summaries and exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(user=user, prize=prize, sequence=len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize, ordered by prize level (high to low), then lottery order."""
        ordered = sorted(
            enumerate(prizes),
            key=lambda item: (prize_level_rank(item[1].name), item[0]),
        )
        result: dict[str, list[Winner]] = {}
        for _, prize in ordered:
            result[prize.name] = [w for w in self._winners if w.prize.name == prize.name]
        return result

    def _sorted_for_export(self, prizes: list[Prize]) -> list[Winner]:
        position: dict[str, int] = {}
        for index, prize in enumerate(prizes):
            position.setdefault(prize.name, index)
        fallback = len(prizes)
        return sorted(
            self._winners,
            key=lambda w: (
                prize_level_rank(w.prize.name),
                position.get(w.prize.name, fallback),
                w.sequence,
            ),
        )

    def export_to_csv(
        self, prizes: list[Prize], output_dir: str | None = None
    ) -> tuple[bool, str]:
        directory = output_dir or os.getcwd()
        filename = f"awards_result_{datetime.now().strftime('%Y%m%d')}.txt"
        path = os.path.join(directory, filename)
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(["Name", "Department", "Prize"])
                for winner in self._sorted_for_export(prizes):
                    writer.writerow(
                        [
                            winner.user.name,
                            winner.user.department,
                            winner.prize.name,
                        ]
                    )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
