"""Lottery rule engine and draw logic."""

import random

from lottery_system.config import (
    CHENG_RU_GROUP,
    FALLBACK_DRAWER,
    FALLBACK_TRIGGER_DRAWERS,
    LI_BIN,
)
from lottery_system.models import Prize, User
from lottery_system.utils import norm


class LotteryManager:
    """Applies lottery rules and performs draws."""

    def __init__(self, users, rng=None):
        self._users: list[User] = list(users)
        self._winner_keys: set[str] = set()
        self._rng = rng or random.Random()
        # Results of the most recent draws by Chen Qixian / Jin Duo:
        # True if the winner belongs to the Cheng Ru group.
        self.last_two_draw_results: list[bool] = []

    @staticmethod
    def _is_cheng_ru(user: User) -> bool:
        return norm(user.department) == norm(CHENG_RU_GROUP)

    def is_fallback_active(self) -> bool:
        """Fallback triggers when the last two draws by Chen/Jin had no Cheng Ru member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def has_won(self, user: User) -> bool:
        return norm(user.name) in self._winner_keys

    def _available_users(self) -> list[User]:
        return [u for u in self._users if not self.has_won(u)]

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = self._available_users()
        drawer = norm(prize.associated_drawer or "")

        # Special rule: Li Bin's prizes only exclude previous winners.
        if drawer == norm(LI_BIN):
            return available

        # Fallback: Ma Jiaqi's pool is forced to Cheng Ru group members.
        if drawer == norm(FALLBACK_DRAWER) and self.is_fallback_active():
            protected = [u for u in available if self._is_cheng_ru(u)]
            if protected:
                return protected

        # Standard rule: exclude previous winners and avoided groups.
        avoided = {norm(g) for g in prize.avoid_groups}
        return [u for u in available if norm(u.department) not in avoided]

    def get_eligible_pool(self, prize: Prize) -> list[User]:
        """Public accessor for the eligible pool of a prize."""
        return self._get_eligible_pool(prize)

    def draw_one(self, prize: Prize):
        """Draw a single winner for the prize. Returns User or None if no candidate."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self._winner_keys.add(norm(user.name))

        drawer = norm(prize.associated_drawer or "")
        trigger_drawers = {norm(d) for d in FALLBACK_TRIGGER_DRAWERS}
        if drawer in trigger_drawers:
            self.last_two_draw_results.append(self._is_cheng_ru(user))
            del self.last_two_draw_results[:-2]
        elif drawer == norm(FALLBACK_DRAWER):
            # Fallback evaluation consumed; require fresh consecutive draws.
            self.last_two_draw_results.clear()
        return user
