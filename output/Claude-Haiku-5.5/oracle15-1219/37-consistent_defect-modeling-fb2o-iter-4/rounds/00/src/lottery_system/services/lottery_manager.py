"""Lottery rule engine: eligibility filtering, special rules and fallback protection."""

from __future__ import annotations

import random
from typing import Optional

from lottery_system.models import (
    DRAWER_CHEN_QIXIAN,
    DRAWER_JIN_DUO,
    DRAWER_LI_BIN,
    DRAWER_MA_JIAQI,
    Prize,
    User,
)


class LotteryManager:
    """Draws winners round by round while enforcing the lottery rules."""

    def __init__(self, users, rng: Optional[random.Random] = None) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        # Results (True = contained a Cheng Ru group member) of the last two
        # rounds drawn by Chen Qixian / Jin Duo, used for Cheng Ru protection.
        self.last_two_draw_results: list[bool] = []
        self._round_has_cheng_ru = False
        self._rng = rng if rng is not None else random.Random()

    def is_winner(self, user: User) -> bool:
        return user.name in self._winner_names

    def _remaining_users(self) -> list[User]:
        return [u for u in self._users if u.name not in self._winner_names]

    def is_cheng_ru_protection_active(self, prize: Prize) -> bool:
        """Ma Jiaqi's round is restricted to Cheng Ru members when the two
        preceding Chen Qixian / Jin Duo rounds both produced no Cheng Ru member."""
        return (
            prize.associated_drawer == DRAWER_MA_JIAQI
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        remaining = self._remaining_users()

        # Special rule: Li Bin only filters previous winners.
        if prize.associated_drawer == DRAWER_LI_BIN:
            return remaining

        # Fallback rule: Cheng Ru group protection (overrides avoidance groups).
        if self.is_cheng_ru_protection_active(prize):
            protected = [u for u in remaining if u.is_cheng_ru_member]
            if protected:
                return protected

        # Basic rule: avoidance-group members remain eligible but are drawn
        # only after all other members.
        avoid = set(prize.avoid_groups)
        primary = [u for u in remaining if u.department not in avoid]
        if primary:
            return primary
        return [u for u in remaining if u.department in avoid]

    def _get_eligible_pool_public(self, prize: Prize) -> list[User]:
        return self._get_eligible_pool(prize)

    def start_round(self, prize: Prize) -> None:
        self._round_has_cheng_ru = False

    def draw_next(self, prize: Prize) -> Optional[User]:
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._winner_names.add(winner.name)
        if winner.is_cheng_ru_member:
            self._round_has_cheng_ru = True
        return winner

    def end_round(self, prize: Prize) -> None:
        if prize.associated_drawer in (DRAWER_CHEN_QIXIAN, DRAWER_JIN_DUO):
            self.last_two_draw_results = (
                self.last_two_draw_results + [self._round_has_cheng_ru]
            )[-2:]
        else:
            self.last_two_draw_results = []
        self._round_has_cheng_ru = False
