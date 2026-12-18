"""Winner recording, ordering, and CSV/TXT export."""

import csv
import io
import os
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Sequence, Union

from lottery_system.models import Prize, User


@dataclass(frozen=True)
class Winner:
    """A single winning record."""

    user: User
    prize_name: str
    order: int
    won_at: str


def prize_level_rank(name: str) -> int:
    """Return the level rank of a prize (1 = highest). Unknown levels rank last."""
    lowered = name.strip().casefold()
    keywords = (
        ("first", 1), ("1st", 1),
        ("second", 2), ("2nd", 2),
        ("third", 3), ("3rd", 3),
    )
    for keyword, rank in keywords:
        if lowered.startswith(keyword):
            return rank
    return 99


def sort_prizes_by_level(prizes: Sequence[Prize]) -> List[Prize]:
    """Sort prizes from high level to low; ties keep the configured round order."""
    indexed = list(enumerate(prizes))
    indexed.sort(key=lambda item: (prize_level_rank(item[1].name), item[0]))
    return [prize for _, prize in indexed]


class ResultManager:
    """Stores all winners of a lottery session."""

    def __init__(self) -> None:
        self._winners: List[Winner] = []

    def add_winner(self, user: User, prize: Union[Prize, str]) -> Winner:
        prize_name = prize.name if isinstance(prize, Prize) else str(prize)
        winner = Winner(
            user=user,
            prize_name=prize_name,
            order=len(self._winners) + 1,
            won_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> List[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: Sequence[Prize]) -> Dict[str, List[Winner]]:
        """Return winners grouped by prize name, ordered by level (high to low).

        Within each prize, winners are in winning time order.
        """
        grouped: Dict[str, List[Winner]] = {}
        for prize in sort_prizes_by_level(prizes):
            grouped[prize.name] = [w for w in self._winners if w.prize_name == prize.name]
        return grouped

    def export_to_csv(self, prizes: Sequence[Prize]):
        """Export the winner list to current_dir/awards_result_YYYYMMDD.txt in CSV format."""
        grouped = self.get_winners_by_prize(prizes)
        date_stamp = datetime.now().strftime("%Y%m%d")
        path = os.path.join(os.getcwd(), f"awards_result_{date_stamp}.txt")
        try:
            buffer = io.StringIO()
            writer = csv.writer(buffer, lineterminator="\n")
            writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
            for winners in grouped.values():
                for winner in winners:
                    writer.writerow(
                        [winner.user.name, winner.user.department, winner.prize_name, winner.won_at]
                    )
            with open(path, "w", encoding="utf-8", newline="") as handle:
                handle.write(buffer.getvalue())
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
