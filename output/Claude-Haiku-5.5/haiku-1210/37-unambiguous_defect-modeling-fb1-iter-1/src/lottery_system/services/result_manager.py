"""Winner recording, summary and CSV export."""
from __future__ import annotations

import csv
import io
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


@dataclass
class Winner:
    """A single winning record."""

    user: User
    prize: Prize
    draw_order: int
    winning_time: datetime

    @property
    def prize_name(self) -> str:
        return self.prize.name


class ResultManager:
    """Keeps the complete winner list and exports it."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(
            user=user,
            prize=prize,
            draw_order=len(self._winners) + 1,
            winning_time=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self) -> list[Winner]:
        """Return all winners in winning order."""
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Return winners grouped by prize name, each list in winning order."""
        result: dict[str, list[Winner]] = {}
        for prize in prizes:
            result.setdefault(prize.name, [])
        for winner in self._winners:
            if winner.prize_name in result:
                result[winner.prize_name].append(winner)
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export winners to current_dir/awards_result_YYYYMMDD.txt in CSV format."""
        try:
            grouped = self.get_winners_by_prize(prizes)
            ordered = sorted(prizes, key=lambda prize: prize.level)
            buffer = io.StringIO()
            writer = csv.writer(buffer)
            writer.writerow(
                ["Prize Level", "Prize Name", "Draw Order", "Name", "Department", "Winning Time"]
            )
            written: set[str] = set()
            for prize in ordered:
                if prize.name in written:
                    continue
                written.add(prize.name)
                for winner in grouped.get(prize.name, []):
                    writer.writerow(
                        [
                            prize.level,
                            prize.name,
                            winner.draw_order,
                            winner.user.name,
                            winner.user.department,
                            winner.winning_time.strftime("%Y-%m-%d %H:%M:%S"),
                        ]
                    )
            file_name = f"awards_result_{datetime.now():%Y%m%d}.txt"
            path = os.path.join(os.getcwd(), file_name)
            with open(path, "w", encoding="utf-8", newline="") as handle:
                handle.write(buffer.getvalue())
            return True, f"Results successfully exported to {path}"
        except OSError as exc:
            return False, f"Export failed: {exc}"
