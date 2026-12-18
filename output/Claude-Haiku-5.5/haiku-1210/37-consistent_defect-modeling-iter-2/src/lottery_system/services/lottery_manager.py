"""Lottery rule engine: eligibility filtering, avoidance tiers, special rules and fallback."""
from __future__ import annotations

import random

from lottery_system.models import (
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    is_cheng_ru,
    normalize,
)


class LotteryManager:
    """Draws winners one by one while enforcing all lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self._winner_keys: set[str] = set()
        # Results (True = the draw contained Cheng Ru members) for the most recent
        # draws of the consecutive lottery persons Chen Qixian and Jin Duo.
        self.last_two_draw_results: list[bool] = []
        self.fallback_applied: bool = False

    # ----------------------------------------------------------------- helpers
    @staticmethod
    def _is_drawer(prize: Prize, drawer_name: str) -> bool:
        return normalize(prize.associated_drawer) == normalize(drawer_name)

    def _fallback_active(self) -> bool:
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _available_users(self) -> list[User]:
        return [u for u in self.users if normalize(u.name) not in self._winner_keys]

    # --------------------------------------------------------------- rule core
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the pool the next winner of `prize` is drawn from."""
        self.fallback_applied = False
        available = self._available_users()
        if not available:
            return []

        # Special rule: Li Bin only filters previous winners.
        if self._is_drawer(prize, LI_BIN):
            return available

        # Fallback (Cheng Ru group protection) for Ma Jiaqi's prize pool.
        if self._is_drawer(prize, MA_JIAQI) and self._fallback_active():
            protected = [u for u in available if is_cheng_ru(u.department)]
            if protected:
                self.fallback_applied = True
                return protected

        # Avoidance tiers: non-avoid members first, avoid-group members afterwards.
        avoid = {normalize(g) for g in (prize.avoid_groups or []) if normalize(g)}
        normal = [u for u in available if normalize(u.department) not in avoid]
        if normal:
            return normal
        return [u for u in available if normalize(u.department) in avoid]

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if nobody is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self._winner_keys.add(normalize(winner.name))
        return winner

    def finish_round(self, prize: Prize, winners: list[User]) -> None:
        """Record the outcome of a finished (or terminated) round for fallback tracking."""
        if self._is_drawer(prize, CHEN_QIXIAN) or self._is_drawer(prize, JIN_DUO):
            contains_cheng_ru = any(is_cheng_ru(u.department) for u in winners)
            self.last_two_draw_results.append(contains_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
