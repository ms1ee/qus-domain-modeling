"""Winner recording, summarising and CSV export."""

import csv
import os
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Tuple

from lottery_system.models import Prize, User, prize_level


TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


@dataclass
class Winner:
    user: User
    prize_name: str
    winning_order: int
    winning_time: datetime

    @property
    def name(self) -> str:
        return self.user.name

    @property
    def department(self) -> str:
        return self.user.department


class ResultManager:
    """Keeps the winner list in winning order."""

    def __init__(self) -> None:
        self._winners: List[Winner] = []
        self._counter: int = 0

    def add_winner(self, user: User, prize: Prize) -> Winner:
        self._counter += 1
        prize_name = getattr(prize, "name", str(prize))
        winner = Winner(user=user, prize_name=prize_name,
                        winning_order=self._counter, winning_time=datetime.now())
        self._winners.append(winner)
        return winner

    def get_winners(self) -> List[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: List[Prize]) -> Dict[str, List[Winner]]:
        result: Dict[str, List[Winner]] = {p.name: [] for p in prizes}
        for winner in self._winners:
            result.setdefault(winner.prize_name, []).append(winner)
        for name in result:
            result[name].sort(key=lambda w: w.winning_order)
        return result

    def get_sorted_winners(self, prizes: List[Prize]) -> List[Winner]:
        """Winners ordered by prize level (high to low), then winning time order."""
        index_of = {p.name: i for i, p in enumerate(prizes)}

        def key(w: Winner) -> Tuple[int, int, int]:
            return (prize_level(w.prize_name),
                    index_of.get(w.prize_name, len(prizes)),
                    w.winning_order)

        return sorted(self._winners, key=key)

    def export_to_csv(self, prizes: List[Prize]) -> Tuple[bool, str]:
        winners = self.get_sorted_winners(prizes)
        if not winners:
            return False, "No winners to export."
        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for w in winners:
                    writer.writerow([w.name, w.department, w.prize_name,
                                     w.winning_time.strftime(TIME_FORMAT)])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
