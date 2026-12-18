"""Winner recording, grouping and CSV export."""

import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize: Prize


class ResultManager:
    """Keeps the winner list in winning order and exports it."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(user=user, prize=prize)
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Map prize name -> winners in winning order (all given prizes included)."""
        result: dict[str, list[Winner]] = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            result.setdefault(winner.prize.name, []).append(winner)
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list to current_dir/awards_result_YYYYMMDD.txt as CSV.

        Format: a header line "Name,Department,Prize", then one line per winner,
        grouped in lottery prize order.
        """
        grouped = self.get_winners_by_prize(prizes)
        path = os.path.join(
            os.getcwd(), f"awards_result_{datetime.now():%Y%m%d}.txt"
        )
        lines = ["Name,Department,Prize"]
        for prize in prizes:
            for winner in grouped.get(prize.name, []):
                lines.append(
                    f"{winner.user.name},{winner.user.department},{prize.name}"
                )
        try:
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write("\n".join(lines) + "\n")
        except OSError as exc:
            return False, f"Export failed: cannot write '{path}': {exc}"
        return True, f"Winner list successfully exported to {path}"
