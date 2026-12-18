"""Lottery rule engine: eligibility filtering, drawing and fallback protection."""
from __future__ import annotations

import random

from lottery_system.constants import (
    CHENG_RU_GROUP,
    FALLBACK_TRIGGER_DRAWERS,
    LI_BIN,
    MA_JIAQI,
)
from lottery_system.models import Prize, User


class LotteryManager:
    """Runs draws while enforcing all lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self.winners: list[User] = []
        # Each entry records whether a draw result of Chen Qixian / Jin Duo
        # contained a Cheng Ru group member. Only the last two entries are kept.
        self.last_two_draw_results: list[bool] = []
        self._rng = random.Random()

    def _winner_names(self) -> set[str]:
        return {u.name for u in self.winners}

    def _fallback_active(self) -> bool:
        """Cheng Ru protection: last two results (Chen Qixian / Jin Duo) both lacked Cheng Ru members."""
        return len(self.last_two_draw_results) >= 2 and not any(
            self.last_two_draw_results[-2:]
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users who may win the given prize right now."""
        taken = self._winner_names()
        base = [u for u in self._users if u.name not in taken]

        if prize.associated_drawer == MA_JIAQI and self._fallback_active():
            return [u for u in base if u.department == CHENG_RU_GROUP]

        if prize.associated_drawer == LI_BIN:
            return base

        avoided = set(prize.avoid_groups)
        return [u for u in base if u.department not in avoided]

    def available_count(self, prize: Prize) -> int:
        """Number of candidates currently eligible for the prize."""
        return len(self._get_eligible_pool(prize))

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner from the eligible pool; returns None if no candidate remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self.winners.append(winner)
        if prize.associated_drawer in FALLBACK_TRIGGER_DRAWERS:
            self.last_two_draw_results.append(winner.department == CHENG_RU_GROUP)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        return winner

    def finish_round(self, prize: Prize, round_winners: list[User]) -> None:
        """Finish a round; Ma Jiaqi's round consumes the fallback protection window."""
        if prize.associated_drawer == MA_JIAQI:
            self.last_two_draw_results = []
