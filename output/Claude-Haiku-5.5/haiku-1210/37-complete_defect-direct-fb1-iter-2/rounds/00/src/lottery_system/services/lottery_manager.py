"""Lottery rule engine.

Rules implemented:
  * Previous winners are always excluded (anti-duplication across all prizes).
  * Avoidance groups are excluded, except when the lottery person is "Li Bin".
  * Cheng Ru group protection: if the last two draws made by Chen Qixian / Jin Duo
    both had no Cheng Ru group winner, Ma Jiaqi's prize pool is forcibly limited to
    eligible Cheng Ru group members (overriding avoidance groups). If no such member
    remains, the normal pool is used.
"""

import random

from lottery_system.config import (
    CHEN_QIXIAN,
    FALLBACK_DRAWER,
    JIN_DUO,
    PROTECTED_GROUP,
    SPECIAL_DRAWER,
)
from lottery_system.models import Prize, User
from lottery_system.services.result_manager import ResultManager


class LotteryManager:
    def __init__(self, users):
        self.users: list[User] = list(users)
        self.result_manager = ResultManager()
        # Cheng Ru group flags (True = winner belonged to Cheng Ru group) of the
        # most recent draws made by Chen Qixian / Jin Duo, oldest first, max 2 entries.
        self.last_two_draw_results: list[bool] = []

    def _won_names(self) -> set[str]:
        return {w.user.name for w in self.result_manager.winners}

    def is_fallback_active(self, prize: Prize) -> bool:
        if prize.associated_drawer != FALLBACK_DRAWER:
            return False
        recent = self.last_two_draw_results[-2:]
        return len(recent) == 2 and not any(recent)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        won = self._won_names()

        if self.is_fallback_active(prize):
            forced = [
                u for u in self.users
                if u.name not in won and u.department == PROTECTED_GROUP
            ]
            if forced:
                return forced

        pool = [u for u in self.users if u.name not in won]
        if prize.associated_drawer != SPECIAL_DRAWER and prize.avoid_groups:
            pool = [u for u in pool if u.department not in prize.avoid_groups]
        return pool

    def draw_one(self, prize: Prize) -> User | None:
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = random.choice(pool)
        self.result_manager.add_winner(user, prize)

        if prize.associated_drawer in (CHEN_QIXIAN, JIN_DUO):
            self.last_two_draw_results.append(user.department == PROTECTED_GROUP)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        return user

    def finish_round(self, prize: Prize) -> None:
        """Called when a prize round ends. Ma Jiaqi's round consumes the protection state."""
        if prize.associated_drawer == FALLBACK_DRAWER:
            self.last_two_draw_results = []
