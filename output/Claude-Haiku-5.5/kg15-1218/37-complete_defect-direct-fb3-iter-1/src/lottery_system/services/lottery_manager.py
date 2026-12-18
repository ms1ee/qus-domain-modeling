"""Lottery rule engine: eligibility filtering, drawing and fallback protection."""

import random

from lottery_system.constants import (
    CHENG_RU_GROUP,
    DRAWER_CHEN_QIXIAN,
    DRAWER_JIN_DUO,
    DRAWER_LI_BIN,
    DRAWER_MA_JIAQI,
)
from lottery_system.models import Prize, User


class LotteryManager:
    """Runs draws for prizes while enforcing all lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self._users = list(users)
        self._winner_names: set[str] = set()
        # Results of the most recent consecutive Chen Qixian / Jin Duo rounds:
        # True if that round produced at least one Cheng Ru group winner.
        self.last_two_draw_results: list[bool] = []
        self._rng = random.Random()

    def is_winner(self, user: User) -> bool:
        """Return True if the user has already won in this lottery."""
        return user.name in self._winner_names

    def is_fallback_active(self, prize: Prize) -> bool:
        """Cheng Ru group protection applies to Ma Jiaqi's prize when neither of the
        last two Chen Qixian / Jin Duo rounds contained Cheng Ru group members."""
        return (
            prize.associated_drawer == DRAWER_MA_JIAQI
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _available_users(self) -> list[User]:
        """Users who have not won yet (anti-duplication)."""
        return [user for user in self._users if user.name not in self._winner_names]

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        pool = self._available_users()

        # Special rule: Li Bin's prizes only exclude previous winners.
        if prize.associated_drawer == DRAWER_LI_BIN:
            return pool

        # Fallback: forced Cheng Ru group pool, overriding avoidance groups.
        if self.is_fallback_active(prize):
            return [user for user in pool if user.department == CHENG_RU_GROUP]

        # Standard rule: exclude avoidance groups.
        if prize.avoid_groups:
            avoid = set(prize.avoid_groups)
            pool = [user for user in pool if user.department not in avoid]
        return pool

    def get_eligible_pool(self, prize: Prize) -> list[User]:
        """Public accessor for the eligible candidates of a prize."""
        return self._get_eligible_pool(prize)

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no candidate is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._winner_names.add(winner.name)
        return winner

    def record_round_result(self, prize: Prize, winners: list[User]) -> None:
        """Update fallback tracking after a round has finished."""
        drawer = prize.associated_drawer
        if drawer in (DRAWER_CHEN_QIXIAN, DRAWER_JIN_DUO):
            has_cheng_ru = any(user.department == CHENG_RU_GROUP for user in winners)
            self.last_two_draw_results.append(has_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif drawer == DRAWER_MA_JIAQI:
            # Ma Jiaqi's round consumes the protection window.
            self.last_two_draw_results = []
