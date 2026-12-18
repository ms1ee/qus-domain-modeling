import csv
import os
from dataclasses import dataclass, field
from datetime import datetime

from lottery_system.models import Prize, User


@dataclass
class Winner:
    user: User
    prize_name: str
    won_at: datetime = field(default_factory=datetime.now)
    order: int = 0


def prize_level_rank(prize_name) -> int:
    lowered = (prize_name or "").casefold()
    for rank, keyword in enumerate(("first", "second", "third"), start=1):
        if keyword in lowered:
            return rank
    return 4


def sort_prizes_by_level(prizes):
    """Sort prizes from high to low level; non-standard prizes keep addition order."""
    return sorted(prizes, key=lambda prize: prize_level_rank(prize.name))


class ResultManager:
    """Keeps the real-time winner list and produces summaries and exports."""

    EXPORT_HEADER = ["Name", "Department", "Prize Name", "Winning Time"]

    def __init__(self):
        self._winners: list[Winner] = []
        self._winner_names: set[str] = set()

    def has_won(self, user) -> bool:
        return user.name in self._winner_names

    def add_winner(self, user, prize) -> Winner:
        prize_name = prize.name if isinstance(prize, Prize) else str(prize)
        winner = Winner(
            user=user,
            prize_name=prize_name,
            won_at=datetime.now(),
            order=len(self._winners) + 1,
        )
        self._winners.append(winner)
        self._winner_names.add(user.name)
        return winner

    def get_all_winners(self) -> list[Winner]:
        return list(self._winners)

    def get_winners_by_prize(self, prizes) -> dict:
        result: dict[str, list[Winner]] = {}
        for prize in sort_prizes_by_level(prizes):
            result[prize.name] = [w for w in self._winners if w.prize_name == prize.name]
        return result

    def export_to_csv(self, prizes) -> tuple[bool, str]:
        filename = f"awards_result_{datetime.now():%Y%m%d}.txt"
        path = os.path.join(os.getcwd(), filename)
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(self.EXPORT_HEADER)
                for prize_name, winners in self.get_winners_by_prize(prizes).items():
                    for winner in winners:
                        writer.writerow([
                            winner.user.name,
                            winner.user.department,
                            prize_name,
                            winner.won_at.strftime("%Y-%m-%d %H:%M:%S"),
                        ])
        except OSError as exc:
            return False, f"Export failed: {exc}"
        return True, f"Winner list successfully exported to {path}"
