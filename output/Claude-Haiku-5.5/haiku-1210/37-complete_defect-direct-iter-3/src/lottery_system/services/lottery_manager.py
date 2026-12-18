"""Lottery rule engine: eligibility pools, fallback protection and draws."""

import random

from lottery_system.models import (
    CHENG_RU_GROUP,
    FALLBACK_TARGET_DRAWER,
    FALLBACK_TRIGGER_DRAWERS,
    LI_BIN,
    Prize,
    User,
)


class LotteryManager:
    """Performs individual draws while enforcing all lottery rules."""

    def __init__(self, users: list[User]):
        self.users = list(users)
        self.winner_names: set[str] = set()
        # Results (True = winner from Cheng Ru group) of the last two draws
        # made by the trigger drawers (Chen Qixian, Jin Duo).
        self.last_two_draw_results: list[bool] = []

    def get_candidates(self, prize: Prize) -> list[User]:
        """Public accessor for the eligible pool of a prize."""
        return self._get_eligible_pool(prize)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        # Anti-duplication: previous winners are always excluded.
        pool = [user for user in self.users if user.name not in self.winner_names]

        # Special rule: Li Bin only filters previous winners.
        if prize.associated_drawer == LI_BIN:
            return pool

        # Fallback (Cheng Ru group protection): overrides avoidance groups.
        if self._cheng_ru_protection_active(prize):
            protected = [user for user in pool if user.department == CHENG_RU_GROUP]
            if protected:
                return protected

        # Basic rule: exclude avoidance groups of the prize.
        return [user for user in pool if user.department not in prize.avoid_groups]

    def _cheng_ru_protection_active(self, prize: Prize) -> bool:
        if prize.associated_drawer != FALLBACK_TARGET_DRAWER:
            return False
        if len(self.last_two_draw_results) < 2:
            return False
        return not any(self.last_two_draw_results)

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if no candidate is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self.winner_names.add(winner.name)
        if prize.associated_drawer in FALLBACK_TRIGGER_DRAWERS:
            self.last_two_draw_results.append(winner.department == CHENG_RU_GROUP)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        return winner
