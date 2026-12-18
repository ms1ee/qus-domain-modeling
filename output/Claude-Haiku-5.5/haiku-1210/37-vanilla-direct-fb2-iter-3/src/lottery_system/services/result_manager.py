"""Winner recording, grouping, ordering and CSV export."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from lottery_system.models import Prize, User
from lottery_system.utils import normalize, prize_level_rank


@dataclass(frozen=True)
class Winner:
    """A winning record. sequence is the global winning order (1-based)."""

    user: User
    prize_name: str
    sequence: int


class ResultManager:
    """Keeps the winner list in real time and produces summaries and exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        prize_name = prize.name if isinstance(prize, Prize) else str(prize)
        winner = Winner(user=user, prize_name=prize_name, sequence=len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winner_names(self) -> set[str]:
        return {normalize(w.user.name) for w in self._winners}

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Return winners grouped by prize name, in winning-time order."""
        return {
            prize.name: [w for w in self._winners if w.prize_name == prize.name]
            for prize in prizes
        }

    def get_sorted_winners(self, prizes: list[Prize]) -> list[Winner]:
        """Winners sorted by prize level (high to low), then prize order, then winning time."""
        index = {prize.name: position for position, prize in enumerate(prizes)}
        fallback_index = len(index)

        def key(winner: Winner) -> tuple[int, int, int]:
            return (
                prize_level_rank(winner.prize_name),
                index.get(winner.prize_name, fallback_index),
                winner.sequence,
            )

        return sorted(self._winners, key=key)

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export the winner list to current_dir/awards_result_YYYYMMDD.txt in CSV format."""
        winners = self.get_sorted_winners(prizes)
        if not winners:
            return False, "No winners to export."

        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
        for winner in winners:
            writer.writerow(
                [winner.user.name, winner.user.department, winner.prize_name, winner.sequence]
            )

        file_path = Path.cwd() / f"awards_result_{date.today().strftime('%Y%m%d')}.txt"
        try:
            file_path.write_text(buffer.getvalue(), encoding="utf-8")
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {file_path}"
