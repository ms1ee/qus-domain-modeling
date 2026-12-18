"""Lottery rule engine."""

import random

from lottery_system.constants import CHEN_QIXIAN, CHENG_RU_GROUP, JIN_DUO, LI_BIN, MA_JIAQI
from lottery_system.models import Prize, User


class LotteryManager:
    """Draws winners while applying the lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        # Results of the most recent draws by Chen Qixian / Jin Duo.
        # True means the winner belonged to the Cheng Ru group.
        self.last_two_draw_results: list[bool] = []

    def mark_as_winner(self, user: User) -> None:
        """Record a person as a winner so they cannot win again."""
        self._winner_names.add(user.name)

    def is_cheng_ru_protection_active(self) -> bool:
        """True when the last two draws by Chen Qixian and Jin Duo both had no Cheng Ru member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        candidates = [user for user in self._users if user.name not in self._winner_names]
        avoid_groups = list(prize.avoid_groups or [])

        if prize.associated_drawer == MA_JIAQI and self.is_cheng_ru_protection_active():
            # Forced to Cheng Ru group members, even if it is an avoidance group.
            return [user for user in candidates if user.department == CHENG_RU_GROUP]

        if prize.associated_drawer == LI_BIN:
            # Relaxed rules: previous winners are still excluded, avoidance groups are not applied.
            return candidates

        return [user for user in candidates if user.department not in avoid_groups]

    def get_eligible_pool(self, prize: Prize) -> list[User]:
        """Public accessor for the eligible pool."""
        return self._get_eligible_pool(prize)

    def draw(self, prize: Prize):
        """Draw one winner for the prize. Returns None if no eligible participant exists."""
        protection_applied = (
            prize.associated_drawer == MA_JIAQI and self.is_cheng_ru_protection_active()
        )
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        winner = random.choice(pool)
        self._winner_names.add(winner.name)

        if prize.associated_drawer in (CHEN_QIXIAN, JIN_DUO):
            self.last_two_draw_results.append(winner.department == CHENG_RU_GROUP)
            del self.last_two_draw_results[:-2]
        elif protection_applied:
            # The fallback applies to the next lottery person only; consume it.
            self.last_two_draw_results.clear()

        return winner
