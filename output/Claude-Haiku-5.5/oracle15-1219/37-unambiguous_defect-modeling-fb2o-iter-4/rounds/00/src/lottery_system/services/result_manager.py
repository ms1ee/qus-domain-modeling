"""Winner recording, grouped summaries and CSV export."""

from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

from lottery_system.models import Prize, User


class Winner:
    """A winning record."""

    def __init__(
        self,
        user: User,
        prize: Prize,
        winning_order: int,
        win_time: datetime | None = None,
    ) -> None:
        self.user = user
        self.prize = prize
        self.winning_order = winning_order
        self.win_time = win_time or datetime.now()

    def __repr__(self) -> str:
        return f"Winner(user={self.user!r}, prize={self.prize.name!r}, order={self.winning_order})"


class ResultManager:
    """Keeps all winners and produces summaries and exports."""

    def __init__(self) -> None:
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        winner = Winner(user, prize, len(self._winners) + 1, datetime.now())
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes: list[Prize]) -> dict[str, list[Winner]]:
        """Group winners by prize name, ordered by prize level (high to low),
        then by winning time order within each prize."""
        indexed = sorted(enumerate(prizes), key=lambda item: (item[1].level, item[0]))
        result: dict[str, list[Winner]] = {}
        for _, prize in indexed:
            if prize.name in result:
                continue
            matched = [winner for winner in self._winners if winner.prize.name == prize.name]
            result[prize.name] = sorted(matched, key=lambda winner: winner.winning_order)
        return result

    def export_to_csv(self, prizes: list[Prize]) -> tuple[bool, str]:
        """Export winners to current_dir/awards_result_YYYYMMDD.txt in CSV format."""
        now = datetime.now()
        path = Path.cwd() / f"awards_result_{now:%Y%m%d}.txt"
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(
                    ["Prize Level", "Prize Name", "Winning Order", "Name", "Department", "Win Time"]
                )
                for winners in self.get_winners_by_prize(prizes).values():
                    for winner in winners:
                        writer.writerow(
                            [
                                winner.prize.level,
                                winner.prize.name,
                                winner.winning_order,
                                winner.user.name,
                                winner.user.department,
                                winner.win_time.strftime("%Y-%m-%d %H:%M:%S"),
                            ]
                        )
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Results successfully exported to {path}"
