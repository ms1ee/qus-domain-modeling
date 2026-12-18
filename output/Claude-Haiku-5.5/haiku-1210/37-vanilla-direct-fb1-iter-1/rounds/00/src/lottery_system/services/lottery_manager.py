"""Lottery rule engine: eligibility filtering, special rules and fallback protection."""

from __future__ import annotations

import random

from lottery_system.models import (
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    drawer_is,
    is_cheng_ru,
    is_same,
    normalize,
)


class LotteryManager:
    """Performs lottery draws while enforcing the configured rules."""

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_keys: set[str] = set()
        # Records whether each recent draw by Chen Qixian / Jin Duo contained
        # Cheng Ru group members. Only the last two results are kept.
        self.last_two_draw_results: list[bool] = []

    def is_winner(self, user: User) -> bool:
        """Return True if the user has already won in this session."""
        return normalize(user.name) in self._winner_keys

    def _should_force_cheng_ru(self, prize: Prize) -> bool:
        """Fallback rule: force Cheng Ru group when the last two results had none."""
        return (
            drawer_is(prize, MA_JIAQI)
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users who may win the given prize right now."""
        available = [u for u in self._users if not self.is_winner(u)]

        # Special rule: Li Bin only filters previous winners.
        if drawer_is(prize, LI_BIN):
            return available

        # Fallback rule overrides avoidance groups.
        if self._should_force_cheng_ru(prize):
            return [u for u in available if is_cheng_ru(u)]

        return [
            u
            for u in available
            if not any(is_same(u.department, group) for group in prize.avoid_groups)
        ]

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one eligible winner for the prize. Returns None if no candidate remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self._winner_keys.add(normalize(winner.name))
        return winner

    def finish_round(self, prize: Prize, winners: list[User]) -> None:
        """Update fallback-rule history after a prize round has ended."""
        if drawer_is(prize, CHEN_QIXIAN) or drawer_is(prize, JIN_DUO):
            hit = any(is_cheng_ru(u) for u in winners)
            self.last_two_draw_results = (self.last_two_draw_results + [hit])[-2:]
        elif drawer_is(prize, MA_JIAQI):
            # The protection has been evaluated for this cycle; start a new one.
            self.last_two_draw_results = []
