import csv
import os
from dataclasses import dataclass
from datetime import datetime

from lottery_system.models import Prize, User


@dataclass
class Winner:
    user: User
    prize: Prize
    winning_order: int      # global winning order
    prize_order: int        # winning order within the same prize
    winning_time: datetime


def sort_prizes_by_level(prizes):
    """Sort prizes from highest level (First) to lowest; custom prizes last.
    Ties keep addition order (stable sort)."""
    return sorted(prizes, key=lambda p: p.level if p.level > 0 else 999)


class ResultManager:
    """Records winners and produces summaries and exports."""

    def __init__(self):
        self._winners: list[Winner] = []

    def add_winner(self, user, prize):
        prize_order = sum(1 for w in self._winners if w.prize.name == prize.name) + 1
        winner = Winner(
            user=user,
            prize=prize,
            winning_order=len(self._winners) + 1,
            prize_order=prize_order,
            winning_time=datetime.now(),
        )
        self._winners.append(winner)
        return winner

    def get_all_winners(self):
        return list(self._winners)

    def get_winners_by_prize(self, prizes):
        result = {prize.name: [] for prize in prizes}
        for winner in self._winners:
            if winner.prize.name in result:
                result[winner.prize.name].append(winner)
        return result

    def export_to_csv(self, prizes):
        date_text = datetime.now().strftime("%Y%m%d")
        path = os.path.join(os.getcwd(), f"awards_result_{date_text}.txt")
        ordered_prizes = sort_prizes_by_level(prizes)
        winners_map = self.get_winners_by_prize(ordered_prizes)
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "Department", "Prize Name", "Winning Time"])
                for prize in ordered_prizes:
                    for winner in winners_map.get(prize.name, []):
                        writer.writerow([
                            winner.user.name,
                            winner.user.department,
                            prize.name,
                            winner.winning_time.strftime("%Y-%m-%d %H:%M:%S"),
                        ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
