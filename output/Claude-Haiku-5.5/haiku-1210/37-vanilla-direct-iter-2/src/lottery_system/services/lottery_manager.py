"""Lottery rule engine: eligibility filtering, drawing and fallback protection."""

from __future__ import annotations

import random

from lottery_system.models import (
    CHENG_RU_GROUP,
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    names_equal,
)
from lottery_system.services.result_manager import ResultManager

FALLBACK_TRIGGER_DRAWERS = (CHEN_QIXIAN, JIN_DUO)
FALLBACK_DRAWER = MA_JIAQI


def is_cheng_ru(user: User) -> bool:
    return names_equal(user.department, CHENG_RU_GROUP)


class LotteryManager:
    """Runs lottery draws under the configured rules."""

    def __init__(self, users: list[User], rng: random.Random | None = None) -> None:
        self.users: list[User] = list(users)
        self.result_manager = ResultManager()
        # Each entry: whether a finished round drawn by Chen Qixian / Jin Duo
        # contained at least one Cheng Ru group member. Keeps the last two.
        self.last_two_draw_results: list[bool] = []
        self._rng = rng or random.Random()

    def _winner_keys(self) -> set[str]:
        return {w.user.name.strip().casefold() for w in self.result_manager.get_all_winners()}

    def is_cheng_ru_fallback_active(self) -> bool:
        """True when the last two lottery persons' rounds both had no Cheng Ru member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        won = self._winner_keys()
        base = [u for u in self.users if u.name.strip().casefold() not in won]
        drawer = prize.associated_drawer

        # Special rule: Li Bin only filters previous winners.
        if names_equal(drawer, LI_BIN):
            return base

        # Fallback rule: Ma Jiaqi's pool is forced to Cheng Ru group members.
        if names_equal(drawer, FALLBACK_DRAWER) and self.is_cheng_ru_fallback_active():
            return [u for u in base if is_cheng_ru(u)]

        avoid = {g.strip().casefold() for g in prize.avoid_groups}
        return [u for u in base if u.department.strip().casefold() not in avoid]

    def eligible_count(self, prize: Prize) -> int:
        return len(self._get_eligible_pool(prize))

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no candidate is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self.result_manager.add_winner(user, prize)
        return user

    def finish_round(self, prize: Prize) -> None:
        """Record the outcome of a finished (or terminated) round for fallback tracking."""
        if not any(names_equal(prize.associated_drawer, d) for d in FALLBACK_TRIGGER_DRAWERS):
            return
        round_winners = self.result_manager.get_winners_by_prize([prize]).get(prize.name, [])
        hit = any(is_cheng_ru(w.user) for w in round_winners)
        self.last_two_draw_results.append(hit)
        self.last_two_draw_results = self.last_two_draw_results[-2:]
