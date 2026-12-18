"""Lottery rule engine."""

from __future__ import annotations

import random

from lottery_system.models import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
)

_TRACKED_DRAWERS = (CHEN_QIXIAN, JIN_DUO)


class LotteryManager:
    """Draws winners while applying the lottery rules.

    Rules:
    - Previous winners are always excluded (anti-duplication).
    - Members of the prize's avoidance groups are excluded from the eligible
      pool. They are only drawn, after all other members are exhausted, as a
      deferred tier.
    - Lottery person "Li Bin" only triggers the previous-winner filter; avoidance
      groups are not applied.
    - Cheng Ru group protection: if the last two draws by Chen Qixian and Jin Duo
      both produced no Cheng Ru Group winner, the next draw by Ma Jiaqi is limited
      to Cheng Ru Group members (even if that group is an avoidance group).
    """

    def __init__(self, users) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        self.last_two_draw_results: list[bool] = []

    @property
    def winner_names(self) -> frozenset[str]:
        return frozenset(self._winner_names)

    def _is_fallback_active(self, drawer: str | None) -> bool:
        return (
            drawer == MA_JIAQI
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _avoid_set(self, prize: Prize) -> set[str]:
        if prize.associated_drawer == LI_BIN:
            return set()
        return set(prize.avoid_groups)

    def _candidates(self) -> list[User]:
        return [user for user in self._users if user.name not in self._winner_names]

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the eligible users for the prize.

        Previous winners and avoidance-group members are excluded, except that
        Li Bin's rounds do not apply the avoidance filter, and the Cheng Ru
        fallback restricts the pool to Cheng Ru Group members when it is active.
        """
        drawer = prize.associated_drawer
        candidates = self._candidates()

        if self._is_fallback_active(drawer):
            protected = [user for user in candidates if user.department == CHENG_RU_GROUP]
            if protected:
                return protected

        avoid = self._avoid_set(prize)
        return [user for user in candidates if user.department not in avoid]

    def _get_deferred_pool(self, prize: Prize) -> list[User]:
        """Avoidance-group members who remain eligible but are drawn last."""
        avoid = self._avoid_set(prize)
        if not avoid:
            return []
        return [
            user
            for user in self._candidates()
            if user.department in avoid
        ]

    def draw_winner(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if nobody is eligible."""
        drawer = prize.associated_drawer
        pool = self._get_eligible_pool(prize)
        if not pool:
            pool = self._get_deferred_pool(prize)
        if not pool:
            return None

        chosen = random.choice(pool)
        self._winner_names.add(chosen.name)

        if drawer in _TRACKED_DRAWERS:
            self.last_two_draw_results.append(chosen.department == CHENG_RU_GROUP)
            if len(self.last_two_draw_results) > 2:
                self.last_two_draw_results.pop(0)
        elif drawer == MA_JIAQI:
            # The fallback trigger is consumed by the draw of the next lottery person.
            self.last_two_draw_results = []

        return chosen
