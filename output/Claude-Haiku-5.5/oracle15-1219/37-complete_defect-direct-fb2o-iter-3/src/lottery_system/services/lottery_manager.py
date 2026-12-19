"""Lottery rule engine: eligibility filtering, fallback protection and drawing."""
from __future__ import annotations

import random

from lottery_system.config import (
    CHENG_RU_GROUP,
    FALLBACK_DRAWER,
    FALLBACK_TRIGGER_DRAWERS,
    LI_BIN,
)
from lottery_system.models import Prize, User


class LotteryManager:
    """Draws winners while enforcing all lottery rules.

    Rules:
      * Previous winners (of any prize) are never drawn again.
      * Normal prizes exclude members of the prize's avoid_groups.
      * Special person Li Bin: only previous winners are filtered; avoid_groups
        are not applied.
      * Fallback (Cheng Ru group protection): last_two_draw_results keeps whether
        the winners of the two most recent draws by Chen Qixian / Jin Duo contained
        a Cheng Ru Group member. If neither contains one, Ma Jiaqi's prize pool is
        forcibly limited to Cheng Ru Group members (overriding avoid_groups).
    """

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        # Results (True = winner belongs to Cheng Ru Group) of the last two draws
        # performed by the fallback trigger lottery persons.
        self.last_two_draw_results: list[bool] = []

    @staticmethod
    def _is_cheng_ru(user: User) -> bool:
        return user.department.strip().casefold() == CHENG_RU_GROUP.casefold()

    def is_winner(self, user: User) -> bool:
        """Return True if the user has already won a prize."""
        return user.name in self._winner_names

    def is_fallback_active(self, prize: Prize) -> bool:
        """Return True if the Cheng Ru fallback restricts this prize's pool."""
        return (
            prize.associated_drawer == FALLBACK_DRAWER
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users who may be drawn for the given prize."""
        available = [user for user in self._users if user.name not in self._winner_names]

        if self.is_fallback_active(prize):
            cheng_ru_pool = [user for user in available if self._is_cheng_ru(user)]
            if cheng_ru_pool:
                return cheng_ru_pool
            # No Cheng Ru members left: fall back to the normal rules.

        if prize.associated_drawer == LI_BIN:
            return available

        avoided = {group.strip().casefold() for group in prize.avoid_groups}
        return [
            user for user in available
            if user.department.strip().casefold() not in avoided
        ]

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no candidate is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        winner = random.choice(pool)
        self._winner_names.add(winner.name)

        if prize.associated_drawer in FALLBACK_TRIGGER_DRAWERS:
            self.last_two_draw_results.append(self._is_cheng_ru(winner))
            del self.last_two_draw_results[:-2]

        return winner
