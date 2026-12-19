"""Winner recording, summary and CSV export."""

from __future__ import annotations

import csv
import datetime
import os
from dataclasses import dataclass, field

from ..models import Prize, User, get_prize_level, same_text


@dataclass
class Winner:
    """A winning record."""

    user: User
    prize_name: str
    order: int
    won_at: datetime.datetime = field(default_factory=datetime.datetime.now)


class ResultManager:
    """Keeps all winners in winning order and produces summaries/exports."""

    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        prize_name = prize.name if isinstance(prize, Prize) else str(prize)
        winner = Winner(user=user, prize_name=prize_name, order=len(self._winners) + 1)
        self._winners.append(winner)
        return winner

    def get_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict:
        """Group winners by prize name, ordered by prize level (high to low).

        Within a prize, winners keep their winning time order.
        """
        prize_list = list(prizes)
        indexed = sorted(
            enumerate(prize_list),
            key=lambda item: (get_prize_level(item[1].name), item[0]),
        )
        result: dict[str, list[Winner]] = {}
        for _, prize in indexed:
            if prize.name in result:
                continue
            result[prize.name] = [
                winner for winner in self._winners
                if same_text(winner.prize_name, prize.name)
            ]
        # Include winners whose prize is not in the supplied list
        known = {name for name in result}
        for winner in self._winners:
            if not any(same_text(winner.prize_name, name) for name in known):
                result.setdefault(winner.prize_name, [])
                known.add(winner.prize_name)
                result[winner.prize_name] = [
                    item for item in self._winners
                    if same_text(item.prize_name, winner.prize_name)
                ]
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        """Export the complete winner list as CSV text into awards_result_YYYYMMDD.txt
        located in the current working directory.
        """
        grouped = self.get_winners_by_prize(prizes)
        rows = [winner for winners in grouped.values() for winner in winners]
        if not rows:
            return False, "No winners to export."

        file_name = f"awards_result_{datetime.date.today():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), file_name)
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(
                    ["Prize", "Name", "Department", "Winning Order", "Winning Time"]
                )
                for winner in rows:
                    writer.writerow([
                        winner.prize_name,
                        winner.user.name,
                        winner.user.department,
                        winner.order,
                        winner.won_at.strftime("%Y-%m-%d %H:%M:%S"),
                    ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
