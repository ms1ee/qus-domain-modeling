"""Winner recording, ordered summaries and CSV export."""

import csv
import os
from dataclasses import dataclass
from datetime import date

from lottery_system.models import Prize, User, normalize


@dataclass(frozen=True)
class Winner:
    """A winning record."""

    user: User
    prize_name: str
    sequence: int  # global winning order, starting at 1


def prize_level(prize_name: str) -> int:
    """Return the level rank of a prize (1 = highest). Unrecognized prizes rank last."""
    lowered = prize_name.casefold()
    for rank, keyword in enumerate(("first prize", "second prize", "third prize"), start=1):
        if keyword in lowered:
            return rank
    return 99


class ResultManager:
    """Keeps the complete winner list for the current lottery."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []
        self._names: set[str] = set()

    def add_winner(self, user: User, prize: Prize) -> Winner:
        key = normalize(user.name)
        if key in self._names:
            raise ValueError(f"{user.name} has already won a prize")
        winner = Winner(user=user, prize_name=prize.name, sequence=len(self._winners) + 1)
        self._winners.append(winner)
        self._names.add(key)
        return winner

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Return winners grouped by prize name, ordered by prize level (high to low).

        Prizes with equal level keep their configured order. Within each prize,
        winners are in winning time order.
        """
        ordered = [
            prize
            for _, prize in sorted(
                enumerate(prizes), key=lambda item: (prize_level(item[1].name), item[0])
            )
        ]
        return {
            prize.name: [w for w in self._winners if w.prize_name == prize.name]
            for prize in ordered
        }

    def _complete_grouping(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Grouping that includes every recorded winner, even for prizes not in `prizes`."""
        grouping = self.get_winners_by_prize(prizes)
        for winner in self._winners:
            if winner.prize_name not in grouping:
                grouping[winner.prize_name] = [
                    w for w in self._winners if w.prize_name == winner.prize_name
                ]
        return grouping

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the complete winner list as CSV into the current directory.

        File name: awards_result_YYYYMMDD.txt
        Columns: Name, Department, Prize. Rows follow the summary order: prize level
        high to low, then winning time order within each prize.
        """
        file_name = f"awards_result_{date.today().strftime('%Y%m%d')}.txt"
        path = os.path.join(os.getcwd(), file_name)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize"])
                for prize_name, winners in self._complete_grouping(prizes).items():
                    for winner in winners:
                        writer.writerow([winner.user.name, winner.user.department, prize_name])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
